# SPDX-License-Identifier: AGPL-3.0-or-later
"""Async HTTP client for Immich."""

from datetime import datetime
from types import TracebackType
from typing import Any, Self
from uuid import UUID

import httpx2
from pydantic import BaseModel

from steward.immich.models import (
    ApiKey,
    ApiKeyInfo,
    AuthStatus,
    BulkResult,
    ImmichAlbum,
    ImmichAsset,
    ImmichPartner,
    ImmichStack,
    ImmichUser,
    LoginResult,
    SearchPage,
    ServerVersion,
)

DEFAULT_TIMEOUT_S = 30.0
SEARCH_PAGE_SIZE = 1000


class ImmichError(Exception):
    """Base class for errors talking to Immich."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        # HTTP status of Immich's answer; None when there was no answer.
        self.status = status


class ImmichUnreachableError(ImmichError):
    """The server did not answer (wrong URL, network problem, timeout)."""


class ImmichAuthError(ImmichError):
    """The API key was rejected."""


class ImmichPermissionError(ImmichError):
    """The API key lacks a permission required by the endpoint."""


class ImmichPinError(ImmichError):
    """Immich refused to open the locked folder: a wrong PIN code, or the user has none."""

    def __init__(self, message: str, *, no_pin: bool) -> None:
        super().__init__(message, 400)
        self.no_pin = no_pin


class ImmichClient:
    """Thin wrapper over the Immich REST API. Use as an async context manager.

    Signs in with the API key of the account, or with `session_token`: the Immich session the
    user connected for the locked folder, which an API key never opens. Such a client is only
    used for locked photos (a session with the folder open sees them in every search)."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        *,
        session_token: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_S,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        headers = auth_headers(api_key, session_token)
        self._http = httpx2.AsyncClient(
            base_url=api_base_url(base_url),
            headers=headers,
            timeout=timeout,
            transport=transport,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def server_version(self) -> ServerVersion:
        return await self._get("/server/version", ServerVersion)

    async def api_key_info(self) -> ApiKeyInfo:
        return await self._get("/api-keys/me", ApiKeyInfo)

    async def current_user(self) -> ImmichUser:
        return await self._get("/users/me", ImmichUser)

    async def search_assets(
        self,
        *,
        page: int = 1,
        size: int = SEARCH_PAGE_SIZE,
        visibility: str | None = None,
        updated_after: datetime | None = None,
        album_id: UUID | None = None,
        with_exif: bool = True,
        with_deleted: bool = False,
    ) -> SearchPage:
        body: dict[str, Any] = {
            "page": page,
            "size": size,
            "withExif": with_exif,
            "withDeleted": with_deleted,
        }
        if visibility is not None:
            body["visibility"] = visibility
        if updated_after is not None:
            body["updatedAfter"] = updated_after.isoformat()
        if album_id is not None:
            body["albumIds"] = [str(album_id)]
        data = (await self._request("POST", "/search/metadata", json=body))["assets"]
        next_page = data.get("nextPage")
        return SearchPage(
            items=[ImmichAsset.model_validate(item) for item in data["items"]],
            next_page=int(next_page) if next_page else None,
        )

    async def smart_search(
        self, query: str, *, size: int = 200, language: str | None = None
    ) -> list[UUID]:
        """The assets that best match a description (CLIP of Immich), best first. Immich gives
        no score, only the order. Needs smart search on in Immich (400 otherwise)."""
        body: dict[str, Any] = {"query": query, "size": size, "page": 1}
        if language:
            body["language"] = language
        data = (await self._request("POST", "/search/smart", json=body))["assets"]
        return [UUID(item["id"]) for item in data["items"]]

    async def partners_sharing_with_me(self) -> list[ImmichPartner]:
        """The users who share their photos with the user (partner sharing); needs
        partner.read."""
        partners = await self._request("GET", "/partners", params={"direction": "shared-with"})
        return [ImmichPartner.model_validate(partner) for partner in partners]

    async def stacks(self) -> list[ImmichStack]:
        """Every stack of the user's photos, with the photos in it; needs stack.read."""
        stacks = await self._request("GET", "/stacks")
        return [ImmichStack.model_validate(stack) for stack in stacks]

    async def albums(self) -> list[ImmichAlbum]:
        """Albums owned by the user and albums shared with them (Immich 3.x lists both)."""
        albums = await self._request("GET", "/albums")
        return [ImmichAlbum.model_validate(album) for album in albums]

    async def create_album(self, name: str, asset_ids: list[UUID]) -> ImmichAlbum:
        body = {"albumName": name, "assetIds": [str(i) for i in asset_ids]}
        return ImmichAlbum.model_validate(await self._request("POST", "/albums", json=body))

    async def rename_album(self, album_id: UUID, name: str) -> ImmichAlbum:
        data = await self._request("PATCH", f"/albums/{album_id}", json={"albumName": name})
        return ImmichAlbum.model_validate(data)

    async def delete_album(self, album_id: UUID) -> None:
        """Deletes the album only; its photos stay in Immich."""
        await self._request("DELETE", f"/albums/{album_id}")

    async def add_to_album(self, album_id: UUID, asset_ids: list[UUID]) -> list[BulkResult]:
        """One result per asset; an asset already in the album fails with "duplicate"."""
        return await self._bulk_results("PUT", f"/albums/{album_id}/assets", asset_ids)

    async def remove_from_album(self, album_id: UUID, asset_ids: list[UUID]) -> list[BulkResult]:
        return await self._bulk_results("DELETE", f"/albums/{album_id}/assets", asset_ids)

    # Password sign-in. The session token is passed explicitly and only lives for one request.

    async def login(self, email: str, password: str) -> LoginResult:
        body = {"email": email, "password": password}
        return LoginResult.model_validate(await self._request("POST", "/auth/login", json=body))

    async def logout(self, access_token: str) -> None:
        await self._request("POST", "/auth/logout", headers=_bearer(access_token))

    # The locked folder, on a client made with `session_token`.

    async def auth_status(self) -> AuthStatus:
        return await self._get("/auth/status", AuthStatus)

    async def unlock_session(self, pin_code: str) -> None:
        """Opens the locked folder for this session: 15 minutes, which Immich extends by
        5 minutes whenever the session is used in its last 5 minutes."""
        try:
            await self._request("POST", "/auth/session/unlock", json={"pinCode": pin_code})
        except ImmichError as exc:
            if exc.status != 400:
                raise
            message = str(exc)
            raise ImmichPinError(message, no_pin="does not have a PIN" in message) from exc

    async def lock_session(self) -> None:
        await self._request("POST", "/auth/session/lock")

    async def logout_session(self) -> None:
        """Ends this client's session in Immich."""
        await self._request("POST", "/auth/logout")

    async def api_keys(self, access_token: str) -> list[ApiKey]:
        keys = await self._request("GET", "/api-keys", headers=_bearer(access_token))
        return [ApiKey.model_validate(key) for key in keys]

    async def create_api_key(self, access_token: str, name: str, permissions: list[str]) -> str:
        """Returns the secret of the new key; Immich never shows it again."""
        body = {"name": name, "permissions": permissions}
        created = await self._request("POST", "/api-keys", json=body, headers=_bearer(access_token))
        return str(created["secret"])

    async def update_api_key(
        self, access_token: str, key_id: UUID, name: str, permissions: list[str]
    ) -> None:
        """Gives the key these permissions (its secret stays the same)."""
        body = {"name": name, "permissions": permissions}
        await self._request(
            "PATCH", f"/api-keys/{key_id}", json=body, headers=_bearer(access_token)
        )

    async def delete_api_key(self, access_token: str, key_id: UUID) -> None:
        await self._request("DELETE", f"/api-keys/{key_id}", headers=_bearer(access_token))

    async def asset(self, asset_id: UUID) -> ImmichAsset:
        return await self._get(f"/assets/{asset_id}", ImmichAsset)

    async def original_head(self, asset_id: UUID, size: int) -> bytes:
        """The first `size` bytes of the original file (or all of it, when Immich sends the
        whole). Needs `asset.download`."""
        try:
            response = await self._http.get(
                f"/assets/{asset_id}/original", headers={"range": f"bytes=0-{size - 1}"}
            )
        except httpx2.HTTPError as exc:
            raise ImmichUnreachableError(f"GET original: {type(exc).__name__}") from exc
        raise_for_status(response, "GET original")
        return response.content[:size]

    async def set_location(self, asset_id: UUID, latitude: float, longitude: float) -> None:
        """Writes coordinates. Immich 3.3 cannot clear them: null is rejected."""
        body = {"latitude": latitude, "longitude": longitude}
        await self._request("PATCH", f"/assets/{asset_id}", json=body)

    async def set_date(self, asset_id: UUID, value: str) -> None:
        """Writes the date the photo was taken ("2023-04-22T19:34:43.500+02:00"): with an offset
        Immich takes the zone from it."""
        await self._request("PATCH", f"/assets/{asset_id}", json={"dateTimeOriginal": value})

    async def set_locations(self, asset_ids: list[UUID], latitude: float, longitude: float) -> None:
        """Writes the same coordinates to several assets in one request."""
        body = {"ids": [str(i) for i in asset_ids], "latitude": latitude, "longitude": longitude}
        await self._request("PATCH", "/assets", json=body)

    async def asset_edits(self, asset_id: UUID) -> list[dict[str, Any]]:
        """Edits (crop, rotate, mirror) Immich applies to the photo, in order (Immich 2.5+)."""
        data = await self._request("GET", f"/assets/{asset_id}/edits")
        return list(data["edits"])

    async def set_asset_edits(self, asset_id: UUID, edits: list[dict[str, Any]]) -> None:
        """Replaces all edits of the photo; Immich makes new thumbnails in the background."""
        await self._request("PUT", f"/assets/{asset_id}/edits", json={"edits": edits})

    async def remove_asset_edits(self, asset_id: UUID) -> None:
        await self._request("DELETE", f"/assets/{asset_id}/edits")

    async def upsert_tag(self, value: str) -> UUID:
        """Id of the tag with this full path ("a/b" is nested); creates the tag if needed."""
        tags = await self._request("PUT", "/tags", json={"tags": [value]})
        return next(UUID(tag["id"]) for tag in tags if tag["value"] == value)

    async def tag_asset(self, tag_id: UUID, asset_id: UUID) -> bool:
        """Adds the tag; False when the asset already had it."""
        return asset_id in await self.tag_assets(tag_id, [asset_id])

    async def untag_asset(self, tag_id: UUID, asset_id: UUID) -> bool:
        return asset_id in await self.untag_assets(tag_id, [asset_id])

    async def tag_assets(self, tag_id: UUID, asset_ids: list[UUID]) -> set[UUID]:
        """Adds the tag; returns the assets that did not have it yet."""
        return await self._bulk_ids("PUT", f"/tags/{tag_id}/assets", asset_ids)

    async def untag_assets(self, tag_id: UUID, asset_ids: list[UUID]) -> set[UUID]:
        return await self._bulk_ids("DELETE", f"/tags/{tag_id}/assets", asset_ids)

    async def _bulk_ids(self, method: str, path: str, asset_ids: list[UUID]) -> set[UUID]:
        results = await self._bulk_results(method, path, asset_ids)
        return {r.id for r in results if r.success}

    async def _bulk_results(
        self, method: str, path: str, asset_ids: list[UUID]
    ) -> list[BulkResult]:
        results = await self._request(method, path, json={"ids": [str(i) for i in asset_ids]})
        return [BulkResult.model_validate(r) for r in results]

    async def _get[M: BaseModel](self, path: str, model: type[M]) -> M:
        return model.model_validate(await self._request("GET", path))

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx2.HTTPError as exc:
            raise ImmichUnreachableError(f"{method} {path}: {type(exc).__name__}") from exc
        raise_for_status(response, f"{method} {path}")
        if not response.content:
            return None
        return response.json()


def auth_headers(api_key: str | None, session_token: str | None = None) -> dict[str, str]:
    """How a request signs in: with the session when given, else with the API key."""
    if session_token:
        return _bearer(session_token)
    return {"x-api-key": api_key} if api_key else {}


def _bearer(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def api_base_url(server_url: str) -> str:
    return server_url.rstrip("/") + "/api"


def raise_for_status(response: httpx2.Response, what: str) -> None:
    if response.status_code == 401:
        raise ImmichAuthError(f"{what}: {_message(response) or 'not signed in'}", 401)
    if response.status_code == 403:
        raise ImmichPermissionError(f"{what}: {_message(response)}", 403)
    if response.is_error:
        raise ImmichError(
            f"{what}: HTTP {response.status_code} {_message(response)}", response.status_code
        )


def _message(response: httpx2.Response) -> str:
    try:
        return str(response.json().get("message", ""))
    except ValueError:
        return response.text[:200]
