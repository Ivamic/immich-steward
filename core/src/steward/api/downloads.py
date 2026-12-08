# SPDX-License-Identifier: AGPL-3.0-or-later
"""Downloading the chosen photos and opening one in Immich (D-311).

One photo comes as its original file, several as one ZIP that Immich makes as it sends it; both
pass through as a stream. A download is a plain link the browser saves by itself (no copy held in
the page): the ids of an archive are sent first and get a short-lived ticket, then the link of
the ticket is followed. Downloading needs the optional `asset.download` permission of the key.
"""

import secrets
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from starlette.background import BackgroundTask

from steward import locked, partners
from steward.api.assets import _api_error, _immich, _readable_asset
from steward.api.selection import AssetIds
from steward.deps import CurrentAccount, DbDep, ImmichFactoryDep, SecretBoxDep, SettingsDep
from steward.errors import ApiError
from steward.immich import ImmichError
from steward.immich.compat import has_permission
from steward.immich.videos import VideoStream, VideoStreamer
from steward.models import Account, Asset

router = APIRouter()

DOWNLOAD_PERMISSION = "asset.download"
# How long the link of an archive can be followed (a download manager may ask again).
TICKET_SECONDS = 120


@dataclass(frozen=True)
class _Ticket:
    account_id: UUID
    asset_ids: tuple[UUID, ...]
    until: float


# Tickets of the archives asked for; few at a time, kept in memory (one process).
_tickets: dict[str, _Ticket] = {}


class DownloadAllowed(BaseModel):
    allowed: bool
    permission: str = DOWNLOAD_PERMISSION


class DownloadIn(BaseModel):
    ids: AssetIds


class DownloadTicket(BaseModel):
    url: str


@router.get("/downloads/allowed")
async def download_allowed(
    account: CurrentAccount,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> DownloadAllowed:
    """Whether the key may download originals."""
    async with _immich(settings, factory, box, account) as client:
        granted = (await client.api_key_info()).permissions
    return DownloadAllowed(allowed=has_permission(granted, DOWNLOAD_PERMISSION))


@router.get("/downloads/original/{asset_id}")
async def original(
    asset_id: UUID,
    request: Request,
    account: CurrentAccount,
    db: DbDep,
    box: SecretBoxDep,
) -> StreamingResponse:
    """The original file of one photo, saved under its own name."""
    asset = await _readable_asset(db, account, asset_id)
    session = await locked.image_session(db, box, asset) if asset.account_id == account.id else None
    name = asset.original_file_name
    # Not held while the file goes out.
    await db.commit()
    streamer = _streamer(request)
    try:
        stream = await streamer.original(
            box.decrypt(account.api_key_encrypted), asset.immich_id, session_token=session
        )
    except ImmichError as exc:
        raise _download_error(exc) from exc
    return _saved(stream, name)


@router.post("/downloads")
async def ask_archive(body: DownloadIn, account: CurrentAccount, db: DbDep) -> DownloadTicket:
    """The link to an archive of these photos, for a short while."""
    assets = await _readable_assets(db, account, body.ids)
    now = time.monotonic()
    for key in [k for k, t in _tickets.items() if t.until < now]:
        del _tickets[key]
    ticket = secrets.token_urlsafe(24)
    _tickets[ticket] = _Ticket(account.id, tuple(a.id for a in assets), now + TICKET_SECONDS)
    return DownloadTicket(url=f"/api/downloads/{ticket}")


@router.get("/downloads/{ticket}")
async def archive(
    ticket: str,
    request: Request,
    account: CurrentAccount,
    db: DbDep,
    box: SecretBoxDep,
) -> StreamingResponse:
    """The archive of a ticket, a ZIP made by Immich."""
    found = _tickets.get(ticket)
    if found is None or found.account_id != account.id or found.until < time.monotonic():
        raise ApiError(404, "download_expired")
    assets = await _readable_assets(db, account, list(found.asset_ids))
    session = await _session(db, box, account, assets)
    count = len(assets)
    # Not held while the archive goes out.
    await db.commit()
    try:
        stream = await _streamer(request).archive(
            box.decrypt(account.api_key_encrypted),
            [a.immich_id for a in assets],
            session_token=session,
        )
    except ImmichError as exc:
        raise _download_error(exc) from exc
    return _saved(stream, f"photos-{date.today().isoformat()}-{count}.zip", "application/zip")


@router.get("/assets/{asset_id}/in-immich")
async def in_immich(
    asset_id: UUID, account: CurrentAccount, db: DbDep, settings: SettingsDep
) -> RedirectResponse:
    """The photo in the web app of Immich."""
    asset = await _readable_asset(db, account, asset_id)
    if not settings.immich_browser_url:
        raise ApiError(404, "immich_url_unknown")
    return RedirectResponse(f"{settings.immich_browser_url}/photos/{asset.immich_id}", 302)


async def _readable_assets(db: DbDep, account: Account, ids: Sequence[UUID]) -> list[Asset]:
    """The photos the account may read: its own and its partners' shared with it, in the order
    asked; an unknown one fails the whole request."""
    found = {a.id: a for a in await db.scalars(select(Asset).where(Asset.id.in_(ids)))}
    assets: list[Asset] = []
    for asset_id in dict.fromkeys(ids):
        asset = found.get(asset_id)
        if asset is None or (
            asset.account_id != account.id and not await partners.may_read(db, account.id, asset)
        ):
            raise ApiError(404, "asset_not_found")
        assets.append(asset)
    return assets


async def _session(
    db: DbDep, box: SecretBoxDep, account: Account, assets: Sequence[Asset]
) -> str | None:
    """The session of the open locked folder, when one of the photos is locked (it reaches the
    others too)."""
    for asset in assets:
        if asset.account_id == account.id and locked.is_locked(asset):
            return await locked.image_session(db, box, asset)
    return None


def _streamer(request: Request) -> VideoStreamer:
    streamer: VideoStreamer | None = request.app.state.videos
    if streamer is None:
        raise ApiError(502, "immich_unreachable")
    return streamer


def _download_error(exc: ImmichError) -> ApiError:
    error = _api_error(exc)
    if error.code == "immich_missing_permissions":
        return ApiError(403, error.code, permissions=[DOWNLOAD_PERMISSION])
    return error


def _saved(stream: VideoStream, name: str, media_type: str | None = None) -> StreamingResponse:
    """Saved by the browser under the name (any letters: RFC 6266)."""
    plain = name.encode("ascii", "replace").decode().replace('"', "_").replace("?", "_")
    headers = stream.headers | {
        "Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}",
        "Cache-Control": "private, no-store",
    }
    if media_type:
        headers["content-type"] = media_type
    return StreamingResponse(
        stream.chunks,
        status_code=stream.status_code,
        headers=headers,
        background=BackgroundTask(stream.aclose),
    )
