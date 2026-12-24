# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
import json
import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from steward.app import create_app
from steward.config import Settings
from steward.db import create_engine
from steward.immich import ImmichClient
from steward.immich.compat import REQUIRED_PERMISSIONS

# Integration tests need a real PostgreSQL with pgvector (CI provides one).
TEST_DATABASE_URL = os.environ.get("STEWARD_TEST_DATABASE_URL")
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://nobody:x@127.0.0.1:1/none"
FAKE_IMMICH_URL = "http://immich.test"
ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"
TABLES = (
    "account, auth_session, locked_folder, asset, album, asset_album, job, location_change, "
    "worker, module_run, "
    "embedding, module_pause, module_display, "
    "map_source_setting, map_tile_usage, map_auto, app_setting, account_setting, "
    "view_neighbor, view_group, view_group_member, view_photo_trash"
)
WORKER_TOKEN = "test-worker-token"


def make_settings(**overrides: Any) -> Settings:
    """Settings isolated from the developer's .env file and STEWARD_* environment variables."""
    values: dict[str, Any] = {
        "database_url": UNREACHABLE_DATABASE_URL,
        "immich_url": None,
        "secret_key": None,
        "static_dir": None,
        "run_jobs": False,
    }
    values |= overrides
    return Settings(_env_file=None, **values)


def _quarters(edits: list[dict[str, Any]]) -> int:
    """Quarter turns of the rotations among Immich edits."""
    return sum(e["parameters"]["angle"] // 90 for e in edits if e["action"] == "rotate")


@dataclass
class FakeImmich:
    """In-memory stand-in for the few Immich endpoints the app calls."""

    version: tuple[int, int, int] = (3, 3, 3)
    valid_key: str = "valid-key"
    permissions: list[str] = field(default_factory=lambda: sorted(REQUIRED_PERMISSIONS))
    user_id: uuid.UUID = field(default_factory=uuid.uuid4)
    # Immich 4 sends null for a name left empty.
    user_name: str | None = "Test User"
    user_is_admin: bool = False
    assets: dict[str, dict[str, Any]] = field(default_factory=dict)
    albums: dict[str, dict[str, Any]] = field(default_factory=dict)
    album_assets: dict[str, list[str]] = field(default_factory=dict)
    search_requests: list[dict[str, Any]] = field(default_factory=list)
    thumbnail_requests: int = 0
    # Query parameters of every thumbnail request, in order.
    thumbnail_params: list[dict[str, str]] = field(default_factory=list)
    # Asset id -> HTTP status Immich answers for its thumbnails (e.g. a broken file).
    thumbnail_status: dict[str, int] = field(default_factory=dict)
    # Thumbnail requests cannot connect, as if Immich were down.
    thumbnails_unreachable: bool = False
    # Asset id -> HTTP status Immich answers for playing its video.
    video_status: dict[str, int] = field(default_factory=dict)
    # The asset ids of every archive asked for, in order.
    archive_requests: list[list[str]] = field(default_factory=list)
    # Asset id -> content of its original file / preview (real images, for cutting parts).
    originals: dict[str, bytes] = field(default_factory=dict)
    previews: dict[str, bytes] = field(default_factory=dict)
    # Tag id -> full value, and asset id -> ids of its tags.
    tags: dict[str, str] = field(default_factory=dict)
    asset_tags: dict[str, set[str]] = field(default_factory=dict)
    location_writes: int = 0
    bulk_location_writes: int = 0
    # Password sign-in: open sessions and API keys created through them (secret -> key).
    email: str = "test@example.com"
    password: str = "secret-password"
    password_login_enabled: bool = True
    sessions: set[str] = field(default_factory=set)
    # The locked folder: the user's PIN code (None: not set) and the sessions that have it open.
    pin_code: str | None = "123456"
    elevated: set[str] = field(default_factory=set)
    # Path of every request made with a session token, in order.
    session_requests: list[str] = field(default_factory=list)
    created_keys: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Changing a key's permissions is refused (as without apiKey.update).
    fail_key_update: bool = False
    # Id of the key `valid_key`, made by the user in Immich.
    key_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    fail_tagging: bool = False
    # Asset id -> its edits (crop, rotate, mirror) as Immich keeps them.
    edits: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    # Editing needs the asset.edit permissions; new thumbnails come with a new thumbhash, unless
    # Immich is slow to make them.
    can_edit: bool = True
    edit_thumbnails_late: bool = False
    # Immich's metadata job turns exactly (0, 0) into "no location".
    clears_null_island: bool = True
    # Asset id -> the location in its file, which that job brings back instead (D-356).
    file_locations: dict[str, dict[str, float]] = field(default_factory=dict)
    # As Immich takes a location (D-322): the zone of the place and its offset in seconds. A
    # photo without a zone of its own is then moved to it, its clock taken for UTC.
    zone_of_place: tuple[str, int] | None = None
    date_writes: list[tuple[str, str]] = field(default_factory=list)
    # Smart search (CLIP): query -> asset ids, best first; off as with machine learning off.
    smart_results: dict[str, list[str]] = field(default_factory=dict)
    smart_search_on: bool = True
    smart_requests: list[dict[str, Any]] = field(default_factory=list)
    # Requests that change an album or its photos.
    album_changes: int = 0
    # Users who share their photos with the user (partner sharing), as GET /partners lists them.
    partners: list[dict[str, Any]] = field(default_factory=list)
    # Stacks of the user's photos: asset ids, the primary first (as POST /stacks makes them).
    stacks: list[list[str]] = field(default_factory=list)

    def add_asset(self, **fields: Any) -> str:
        """Adds an asset in the Immich API shape; returns its id."""
        asset_id = str(uuid.uuid4())
        taken = fields.pop("taken", "2024-05-01T10:00:00")
        exif = {"dateTimeOriginal": taken + "+00:00", "make": "Canon", "model": "EOS 300D"}
        exif |= fields.pop("exif", {})
        self.assets[asset_id] = {
            "id": asset_id,
            "ownerId": str(self.user_id),
            "type": "IMAGE",
            "visibility": "timeline",
            "originalFileName": f"IMG_{len(self.assets):04}.JPG",
            "fileCreatedAt": taken + "Z",
            "localDateTime": taken + "Z",
            "updatedAt": "2026-01-01T00:00:00Z",
            "isTrashed": False,
            "exifInfo": exif,
        } | fields
        return asset_id

    def add_album(self, name: str, asset_ids: list[str], **fields: Any) -> str:
        album_id = str(uuid.uuid4())
        self.albums[album_id] = {
            "id": album_id,
            "albumName": name,
            "assetCount": len(asset_ids),
            "updatedAt": "2026-01-01T00:00:00Z",
            "shared": False,
            "albumThumbnailAssetId": asset_ids[0] if asset_ids else None,
            "albumUsers": [{"user": {"id": str(self.user_id)}, "role": "owner"}],
        } | fields
        self.album_assets[album_id] = list(asset_ids)
        return album_id

    def _allowed(self, permission: str) -> bool:
        return "all" in self.permissions or permission in self.permissions

    def _albums(self, request: httpx2.Request, parts: list[str]) -> httpx2.Response:
        """/api/albums[/{id}[/assets]], as Immich 3.x answers them."""
        method = request.method
        if len(parts) == 3:
            if method == "GET":
                return _json(list(self.albums.values()))
            if not self._allowed("album.create"):
                return _json({"message": "Missing required permission: album.create"}, 403)
            body = json.loads(request.content)
            album_id = self.add_album(body["albumName"], body.get("assetIds", []))
            return _json(self.albums[album_id], 201)
        album = self.albums.get(parts[3])
        if album is None:
            return _json({"message": "Not found or no album.read access"}, 400)
        self.album_changes += 1
        if len(parts) == 4:
            permission = {"PATCH": "album.update", "DELETE": "album.delete"}[method]
            if not self._allowed(permission):
                return _json({"message": f"Missing required permission: {permission}"}, 403)
            if method == "DELETE":
                del self.albums[parts[3]]
                del self.album_assets[parts[3]]
                return httpx2.Response(204)
            album["albumName"] = json.loads(request.content)["albumName"]
            album["updatedAt"] = datetime.now(UTC).isoformat()
            return _json(album)
        permission = "albumAsset.create" if method == "PUT" else "albumAsset.delete"
        if not self._allowed(permission):
            return _json({"message": f"Missing required permission: {permission}"}, 403)
        members = self.album_assets[parts[3]]
        results: list[dict[str, Any]] = []
        for asset_id in json.loads(request.content)["ids"]:
            if asset_id not in self.assets:
                results.append({"id": asset_id, "success": False, "error": "no_permission"})
            elif method == "PUT" and asset_id in members:
                results.append({"id": asset_id, "success": False, "error": "duplicate"})
            elif method == "DELETE" and asset_id not in members:
                results.append({"id": asset_id, "success": False, "error": "not_found"})
            else:
                if method == "PUT":
                    members.append(asset_id)
                else:
                    members.remove(asset_id)
                results.append({"id": asset_id, "success": True})
        album["assetCount"] = len(members)
        # As Immich 3.4: adding photos marks the album changed, taking them out does not.
        if method == "PUT" and any(r["success"] for r in results):
            album["updatedAt"] = datetime.now(UTC).isoformat()
        return _json(results)

    def _search(self, body: dict[str, Any]) -> httpx2.Response:
        self.search_requests.append(body)
        items = list(self.assets.values())
        if "albumIds" in body:
            members = set(self.album_assets.get(body["albumIds"][0], []))
            items = [a for a in items if a["id"] in members]
        items = [a for a in items if a["visibility"] == body.get("visibility", "timeline")]
        if not body.get("withDeleted"):
            items = [a for a in items if not a["isTrashed"]]
        if "updatedAfter" in body:
            after = datetime.fromisoformat(body["updatedAfter"])
            items = [a for a in items if datetime.fromisoformat(a["updatedAt"]) > after]
        if not body.get("withExif"):
            items = [{k: v for k, v in a.items() if k != "exifInfo"} for a in items]
        page, size = body.get("page", 1), body.get("size", 250)
        chunk = items[(page - 1) * size : page * size]
        next_page = str(page + 1) if page * size < len(items) else None
        return _json({"assets": {"items": chunk, "nextPage": next_page}})

    def tag_values(self, asset_id: str) -> set[str]:
        return {self.tags[tag_id] for tag_id in self.asset_tags.get(asset_id, set())}

    def _asset(self, request: httpx2.Request, asset_id: str) -> httpx2.Response:
        asset = self.assets.get(asset_id)
        if asset is None:
            return _json({"message": "Not found"}, 400)
        if request.method == "PATCH":
            body = json.loads(request.content)
            if "dateTimeOriginal" in body and "latitude" not in body:
                self._write_date(asset_id, body["dateTimeOriginal"])
                return _json(asset)
            if not all(isinstance(body.get(k), (int, float)) for k in ("latitude", "longitude")):
                return _json({"message": "Validation failed"}, 400)
            self.location_writes += 1
            point = {"latitude": body["latitude"], "longitude": body["longitude"]}
            if self.clears_null_island and point == {"latitude": 0, "longitude": 0}:
                point = {"latitude": None, "longitude": None}
                point |= self.file_locations.get(asset_id, {})
            asset["exifInfo"] |= point
            self._take_zone(asset)
        return _json(asset)

    def _take_zone(self, asset: dict[str, Any]) -> None:
        """A photo with a location and no zone of its file gets the zone of the place: shown at
        its `dateTimeOriginal` in it."""
        exif = asset["exifInfo"]
        zone = exif.get("timeZone")
        if self.zone_of_place is None or exif.get("latitude") is None:
            return
        if zone is not None and zone.startswith("UTC") and not exif.get("zoneWritten"):
            return
        name, offset_s = self.zone_of_place
        taken = datetime.fromisoformat(exif["dateTimeOriginal"]).astimezone(UTC)
        exif["timeZone"] = name
        shown = taken.replace(tzinfo=None) + timedelta(seconds=offset_s)
        asset["localDateTime"] = shown.isoformat(timespec="milliseconds") + "Z"

    def _write_date(self, asset_id: str, value: str) -> None:
        """A date with an offset: the moment it says, shown in the zone of the place; without
        one, shown as it reads."""
        self.date_writes.append((asset_id, value))
        asset = self.assets[asset_id]
        given = datetime.fromisoformat(value)
        exif = asset["exifInfo"]
        # Without an offset: taken for UTC, as a camera without a zone.
        exif["zoneWritten"] = given.tzinfo is not None
        if given.tzinfo is None:
            given = given.replace(tzinfo=UTC)
        exif["dateTimeOriginal"] = given.astimezone(UTC).isoformat()
        asset["localDateTime"] = given.replace(tzinfo=None).isoformat(timespec="milliseconds") + "Z"
        self._take_zone(asset)

    def _bulk_update(self, body: dict[str, Any]) -> httpx2.Response:
        """PATCH /assets: Immich answers 204 and ignores ids it does not know."""
        self.bulk_location_writes += 1
        point = {"latitude": body["latitude"], "longitude": body["longitude"]}
        cleared = self.clears_null_island and point == {"latitude": 0, "longitude": 0}
        if cleared:
            point = {"latitude": None, "longitude": None}
        for asset_id in body["ids"]:
            if asset_id in self.assets:
                self.assets[asset_id]["exifInfo"] |= point
                if cleared:
                    self.assets[asset_id]["exifInfo"] |= self.file_locations.get(asset_id, {})
                self._take_zone(self.assets[asset_id])
        return httpx2.Response(204)

    def _upsert_tags(self, values: list[str]) -> httpx2.Response:
        by_value = {value: tag_id for tag_id, value in self.tags.items()}
        for value in values:
            by_value.setdefault(value, str(uuid.uuid4()))
            self.tags[by_value[value]] = value
        return _json([{"id": by_value[value], "value": value} for value in values])

    def _tag_assets(self, request: httpx2.Request, tag_id: str) -> httpx2.Response:
        if self.fail_tagging:
            return _json({"message": "Missing required permission: tag.asset"}, 403)
        results = []
        for asset_id in json.loads(request.content)["ids"]:
            tags = self.asset_tags.setdefault(asset_id, set())
            present = tag_id in tags
            if request.method == "PUT":
                tags.add(tag_id)
                ok = not present
            else:
                tags.discard(tag_id)
                ok = present
            results.append({"id": asset_id, "success": ok} | ({} if ok else {"error": "duplicate"}))
        return _json(results)

    def _login(self, body: dict[str, Any]) -> httpx2.Response:
        if not self.password_login_enabled:
            return _json({"message": "Password login has been disabled"}, 400)
        if (body.get("email"), body.get("password")) != (self.email, self.password):
            return _json({"message": "Incorrect email or password"}, 401)
        token = str(uuid.uuid4())
        self.sessions.add(token)
        return _json({"accessToken": token, "userId": str(self.user_id), "name": self.user_name})

    def _session_request(self, request: httpx2.Request, token: str) -> httpx2.Response:
        self.session_requests.append(request.url.path)
        if token not in self.sessions:
            return _json({"message": "Invalid user token"}, 401)
        path, method = request.url.path, request.method
        if path == "/api/auth/logout":
            self.sessions.discard(token)
            self.elevated.discard(token)
            return _json({"successful": True})
        if path == "/api/users/me":
            return _json({"id": str(self.user_id), "name": self.user_name, "email": self.email})
        if path == "/api/auth/status":
            return _json(
                {
                    "pinCode": self.pin_code is not None,
                    "password": True,
                    "isElevated": token in self.elevated,
                    "pinExpiresAt": "2026-01-01T00:15:00.000Z" if token in self.elevated else None,
                }
            )
        if path == "/api/auth/session/unlock":
            if self.pin_code is None:
                return _json({"message": "User does not have a PIN code"}, 400)
            if json.loads(request.content).get("pinCode") != self.pin_code:
                return _json({"message": "Wrong PIN code"}, 400)
            self.elevated.add(token)
            return httpx2.Response(204)
        if path == "/api/auth/session/lock":
            self.elevated.discard(token)
            return httpx2.Response(204)
        if path == "/api/api-keys" and method == "GET":
            return _json([{"id": k["id"], "name": k["name"]} for k in self.created_keys.values()])
        if path == "/api/api-keys" and method == "POST":
            body = json.loads(request.content)
            secret = f"created-{len(self.created_keys)}-{uuid.uuid4()}"
            key = {
                "id": str(uuid.uuid4()),
                "name": body["name"],
                "permissions": body["permissions"],
            }
            self.created_keys[secret] = key
            return _json({"secret": secret, "apiKey": key} | key)
        if path.startswith("/api/api-keys/") and method == "PATCH":
            key_id = path.rsplit("/", 1)[1]
            if self.fail_key_update:
                return _json({"message": "Missing required permission: apiKey.update"}, 403)
            body = json.loads(request.content)
            for key in self.created_keys.values():
                if key["id"] == key_id:
                    key.update(name=body["name"], permissions=body["permissions"])
                    return _json(key)
            return _json({"message": "API key not found"}, 400)
        if path.startswith("/api/api-keys/") and method == "DELETE":
            key_id = path.rsplit("/", 1)[1]
            self.created_keys = {s: k for s, k in self.created_keys.items() if k["id"] != key_id}
            return httpx2.Response(204)
        return self._route(request, elevated=token in self.elevated)

    def _locked_ids(self, request: httpx2.Request) -> list[str]:
        """The assets a request is about (path or body), as Immich checks access to them."""
        parts = request.url.path.split("/")
        ids = [parts[3]] if len(parts) >= 4 and parts[2] == "assets" and parts[3] else []
        if (request.method == "PATCH" and request.url.path == "/api/assets") or (
            request.method == "PUT" and len(parts) == 5 and parts[2] == "tags"
        ):
            ids += json.loads(request.content).get("ids", [])
        return [i for i in ids if self.assets.get(i, {}).get("visibility") == "locked"]

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path == "/api/server/version":
            major, minor, patch = self.version
            return _json({"major": major, "minor": minor, "patch": patch})
        if path == "/api/auth/login":
            return self._login(json.loads(request.content))
        bearer = request.headers.get("authorization", "")
        if bearer.startswith("Bearer "):
            return self._session_request(request, bearer.removeprefix("Bearer "))
        key = request.headers.get("x-api-key")
        if key != self.valid_key and key not in self.created_keys:
            return _json({"message": "Invalid API key"}, 401)
        if path == "/api/api-keys/me":
            if key in self.created_keys:
                return _json(self.created_keys[key])
            return _json({"id": self.key_id, "name": "my key", "permissions": self.permissions})
        # An API key never opens the locked folder.
        return self._route(request, elevated=False)

    def _route(self, request: httpx2.Request, *, elevated: bool) -> httpx2.Response:
        path = request.url.path
        if not elevated and self._locked_ids(request):
            return _json({"message": "Not found or no asset.read access"}, 400)
        if path == "/api/search/metadata":
            body = json.loads(request.content)
            if body.get("visibility") == "locked" and not elevated:
                return _json({"message": "Elevated permission is required"}, 401)
            return self._search(body)
        if path == "/api/users/me":
            if "user.read" not in self.permissions and "all" not in self.permissions:
                return _json({"message": "Missing required permission: user.read"}, 403)
            return _json(
                {
                    "id": str(self.user_id),
                    "name": self.user_name,
                    "email": "test@example.com",
                    "isAdmin": self.user_is_admin,
                }
            )
        if path == "/api/stacks":
            if not self._allowed("stack.read"):
                return _json({"message": "Missing required permission: stack.read"}, 403)
            return _json(
                [
                    {
                        "id": str(uuid.uuid5(uuid.NAMESPACE_OID, ids[0])),
                        "primaryAssetId": ids[0],
                        "assets": [self.assets[i] for i in ids],
                    }
                    for ids in self.stacks
                ]
            )
        if path == "/api/partners":
            if request.url.params.get("direction") != "shared-with":
                return _json({"message": "direction is required"}, 400)
            if not self._allowed("partner.read"):
                return _json({"message": "Missing required permission: partner.read"}, 403)
            return _json(self.partners)
        if path.startswith("/api/assets/") and path.endswith("/video/playback"):
            return self._video(request, path.split("/")[3])
        if path.startswith("/api/assets/") and path.endswith("/thumbnail"):
            asset_id = path.split("/")[3]
            if asset_id not in self.assets:
                return _json({"message": "Not found"}, 400)
            if self.thumbnails_unreachable:
                raise httpx2.ConnectError("connection refused", request=request)
            if asset_id in self.thumbnail_status:
                return _json({"message": "Thumbnail failed"}, self.thumbnail_status[asset_id])
            self.thumbnail_requests += 1
            self.thumbnail_params.append(dict(request.url.params))
            size = request.url.params.get("size")
            if size == "fullsize":
                return httpx2.Response(302, headers={"location": "original?"})
            if size == "preview" and asset_id in self.previews:
                return httpx2.Response(
                    200, content=self.previews[asset_id], headers={"content-type": "image/jpeg"}
                )
            return httpx2.Response(
                200,
                content=f"image:{asset_id}:{size}".encode(),
                headers={"content-type": "image/webp"},
            )
        parts = path.split("/")
        if len(parts) == 5 and parts[2] == "assets" and parts[4] == "edits":
            return self._edits(request, parts[3])
        if path == "/api/assets" and request.method == "PATCH":
            return self._bulk_update(json.loads(request.content))
        if len(parts) == 4 and parts[2] == "assets" and request.method in ("GET", "PATCH"):
            return self._asset(request, parts[3])
        if path == "/api/tags" and request.method == "PUT":
            return self._upsert_tags(json.loads(request.content)["tags"])
        if len(parts) == 5 and parts[2] == "tags" and parts[4] == "assets":
            return self._tag_assets(request, parts[3])
        if path == "/api/download/archive" and request.method == "POST":
            if "asset.download" not in self.permissions and "all" not in self.permissions:
                return _json({"message": "Missing required permission: asset.download"}, 403)
            asked = json.loads(request.content)["assetIds"]
            self.archive_requests.append(asked)
            if any(i not in self.assets for i in asked):
                return _json({"message": "Not found"}, 400)
            return httpx2.Response(
                200, content=archive_bytes(asked), headers={"content-type": "application/zip"}
            )
        if path.startswith("/api/assets/") and path.endswith("/original"):
            if "asset.download" not in self.permissions:
                return _json({"message": "Missing required permission: asset.download"}, 403)
            content = self.originals.get(path.split("/")[3], b"original")
            return httpx2.Response(200, content=content, headers={"content-type": "image/jpeg"})
        if path == "/api/search/smart":
            body = json.loads(request.content)
            self.smart_requests.append(body)
            if not self.smart_search_on:
                return _json({"message": "Smart search is not enabled"}, 400)
            found = self.smart_results.get(body["query"], [])[: body.get("size", 100)]
            items = [self.assets[i] for i in found if i in self.assets]
            return _json({"assets": {"items": items, "nextPage": None}})
        if parts[2] == "albums" and (len(parts) == 3 or len(parts) == 4 or parts[4] == "assets"):
            return self._albums(request, parts)
        return _json({"message": "Not found"}, 404)

    def _video(self, request: httpx2.Request, asset_id: str) -> httpx2.Response:
        """The bytes of a video, or the part of them asked by `Range: bytes=a-b`."""
        if asset_id not in self.assets:
            return _json({"message": "Not found"}, 400)
        if asset_id in self.video_status:
            return _json({"message": "Playback failed"}, self.video_status[asset_id])
        content = video_bytes(asset_id)
        headers = {"content-type": "video/mp4", "accept-ranges": "bytes"}
        byte_range = request.headers.get("range")
        if not byte_range:
            return httpx2.Response(200, content=content, headers=headers)
        first, last = byte_range.removeprefix("bytes=").split("-")
        start, end = int(first), int(last) if last else len(content) - 1
        headers["content-range"] = f"bytes {start}-{end}/{len(content)}"
        return httpx2.Response(206, content=content[start : end + 1], headers=headers)

    def _edits(self, request: httpx2.Request, asset_id: str) -> httpx2.Response:
        if not self.can_edit:
            return _json({"message": "Missing required permission: asset.edit.get"}, 403)
        if request.method == "GET":
            edits = [e | {"id": str(uuid.uuid4())} for e in self.edits.get(asset_id, [])]
            return _json({"assetId": asset_id, "edits": edits})
        if self.assets[asset_id]["type"] != "IMAGE":
            return _json({"message": "Only images can be edited"}, 400)
        before = _quarters(self.edits.get(asset_id, []))
        if request.method == "PUT":
            self.edits[asset_id] = json.loads(request.content)["edits"]
        else:
            self.edits.pop(asset_id, None)
        # As Immich: the sides of a photo turned a quarter change places.
        asset = self.assets[asset_id]
        if (_quarters(self.edits.get(asset_id, [])) - before) % 2:
            asset["width"], asset["height"] = asset.get("height"), asset.get("width")
        self.assets[asset_id]["isEdited"] = asset_id in self.edits
        if not self.edit_thumbnails_late:
            self.assets[asset_id]["thumbhash"] = f"edited-{uuid.uuid4().hex[:8]}"
        if request.method == "PUT":
            return _json({"assetId": asset_id, "edits": self.edits[asset_id]})
        return httpx2.Response(204)

    @property
    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handler)

    def factory(
        self, base_url: str, api_key: str | None = None, *, session_token: str | None = None
    ) -> ImmichClient:
        return ImmichClient(
            base_url, api_key, session_token=session_token, transport=self.transport
        )


def archive_bytes(asset_ids: list[str]) -> bytes:
    """What the fake Immich sends as the ZIP of these assets."""
    return b"zip:" + ",".join(asset_ids).encode()


def video_bytes(asset_id: str) -> bytes:
    """What the fake Immich plays for a video: long enough to ask for parts of it."""
    return f"video:{asset_id};".encode() * 200


def _json(body: Any, status: int = 200) -> httpx2.Response:
    return httpx2.Response(status, json=body)


@pytest.fixture
def fake_immich() -> FakeImmich:
    return FakeImmich()


@pytest.fixture(scope="session")
def migrated_database() -> str:
    if not TEST_DATABASE_URL:
        pytest.skip("STEWARD_TEST_DATABASE_URL is not set")
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return TEST_DATABASE_URL


@pytest.fixture
def database(migrated_database: str) -> str:
    """A migrated test database with all tables emptied."""

    async def truncate() -> None:
        engine = create_engine(migrated_database)
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {TABLES} CASCADE"))
        await engine.dispose()

    asyncio.run(truncate())
    return migrated_database


@pytest.fixture
def client(database: str, fake_immich: FakeImmich) -> Iterator[TestClient]:
    settings = make_settings(
        database_url=database,
        immich_url=FAKE_IMMICH_URL,
        secret_key="s" * 32,
        worker_token=WORKER_TOKEN,
    )
    app = create_app(settings, fake_immich.factory, fake_immich.transport)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def signed_in(client: TestClient) -> TestClient:
    assert client.post("/api/auth/login", json={"api_key": "valid-key"}).status_code == 200
    return client


def run_jobs(client: TestClient) -> None:
    runner = client.app.state.job_runner  # type: ignore[attr-defined]
    while client.portal.call(runner.run_once):  # type: ignore[union-attr]
        pass


def sync(client: TestClient, full: bool | None = None) -> dict[str, Any]:
    job = client.post("/api/library/sync", json={"full": full})
    assert job.status_code == 202
    run_jobs(client)
    library: dict[str, Any] = client.get("/api/library").json()
    return library


@pytest.fixture(autouse=True)
def fresh_pace() -> None:
    """The pace of the background comparisons is kept by the process: every test starts anew."""
    from steward import details

    details._pace["left"] = None


@pytest.fixture(autouse=True)
def quick_time_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake Immich reads a photo again at once: no waiting for it (`time_fix`)."""
    from steward import time_fix

    monkeypatch.setattr(time_fix, "POLL_S", 0.0)
