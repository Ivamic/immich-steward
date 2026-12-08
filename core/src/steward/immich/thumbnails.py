# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fetching thumbnails and previews from Immich through one shared connection pool.

A gallery page requests dozens of images at once; the pool keeps connections alive and caps
the number of parallel requests, so that the app does not overload Immich.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

import httpx2

from steward.immich.client import (
    ImmichError,
    ImmichPermissionError,
    ImmichUnreachableError,
    api_base_url,
    auth_headers,
    raise_for_status,
)

# fullsize: for web-friendly originals Immich redirects to the original file, which needs the
# optional asset.download permission; without it the preview is returned instead.
ThumbnailSize = Literal["thumbnail", "preview", "fullsize"]

# Immich returns the images of a photo as it was before its edits (rotation, crop) unless asked
# for the edited ones; then it falls back to the unedited ones when there are none. Only the full
# size must not be asked edited for an unedited photo: Immich would no longer redirect to the
# original file.

MAX_PARALLEL_REQUESTS = 8
TIMEOUT_S = 30.0
# The status of the answer to an asker that is gone (as nginx logs it): nobody reads it.
CLIENT_GONE = 499


class Abandoned(Exception):
    """The one who asked no longer waits (the browser scrolled past the thumbnail): Immich is not
    asked, and the place in the queue goes to the next request."""


@dataclass(frozen=True)
class Image:
    content: bytes
    media_type: str


class ThumbnailFetcher:
    def __init__(self, server_url: str, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._http = httpx2.AsyncClient(
            base_url=api_base_url(server_url),
            timeout=TIMEOUT_S,
            transport=transport,
            limits=httpx2.Limits(
                max_connections=MAX_PARALLEL_REQUESTS,
                max_keepalive_connections=MAX_PARALLEL_REQUESTS,
            ),
        )
        # The queue for the pool, in order of asking: a request let in checks that its asker
        # still waits before it takes one of the places.
        self._slots = asyncio.Semaphore(MAX_PARALLEL_REQUESTS)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def fetch(
        self,
        api_key: str,
        asset_id: UUID,
        size: ThumbnailSize,
        edited: bool = False,
        *,
        session_token: str | None = None,
        gone: Callable[[], Awaitable[bool]] | None = None,
    ) -> Image:
        """The image as Immich shows it: with the edits of the photo when `edited` (from Immich's
        `isEdited`). A locked photo is got with the session of the open folder. `gone`: whether
        the asker stopped waiting, asked when the request's turn comes (`Abandoned`)."""
        auth = auth_headers(api_key, session_token)
        try:
            return await self._fetch(auth, asset_id, size, edited or size != "fullsize", gone)
        except ImmichPermissionError:
            if size != "fullsize":
                raise
            return await self._fetch(auth, asset_id, "preview", True, gone)

    async def _fetch(
        self,
        auth: dict[str, str],
        asset_id: UUID,
        size: ThumbnailSize,
        edited: bool,
        gone: Callable[[], Awaitable[bool]] | None,
    ) -> Image:
        async with self._slots:
            if gone is not None and await gone():
                raise Abandoned
            return await self._get(auth, asset_id, size, edited)

    async def _get(
        self, auth: dict[str, str], asset_id: UUID, size: ThumbnailSize, edited: bool
    ) -> Image:
        path = f"/assets/{asset_id}/thumbnail"
        params = {"size": size} | ({"edited": "true"} if edited else {})
        try:
            response = await self._http.get(
                path,
                params=params,
                headers=auth,
                follow_redirects=size == "fullsize",
            )
        except httpx2.ConnectError as exc:
            raise ImmichUnreachableError(f"GET {path}: {type(exc).__name__}") from exc
        except httpx2.HTTPError as exc:
            # Immich answers but not in time, e.g. while it makes the preview of a huge file:
            # a problem of this photo rather than of the server.
            raise ImmichError(f"GET {path}: {type(exc).__name__}") from exc
        raise_for_status(response, f"GET {path}")
        media_type = response.headers.get("content-type", "application/octet-stream")
        return Image(response.content, media_type)
