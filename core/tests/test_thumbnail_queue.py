# SPDX-License-Identifier: AGPL-3.0-or-later
"""Thumbnails waiting for Immich hold up nothing else (D-299): not a connection to the database,
not a place in the queue once the browser stopped waiting."""

import asyncio
from typing import Any
from uuid import uuid4

import httpx2
import pytest
from conftest import FAKE_IMMICH_URL, FakeImmich, sync
from fastapi.testclient import TestClient

from steward.immich.thumbnails import Abandoned, ThumbnailFetcher


def blocked_transport(
    fake: FakeImmich,
) -> tuple[httpx2.MockTransport, asyncio.Event, asyncio.Event]:
    """Immich answers a thumbnail only once let go; `asked` is set when one is asked for."""
    asked, let_go = asyncio.Event(), asyncio.Event()

    async def handler(request: httpx2.Request) -> httpx2.Response:
        asked.set()
        await let_go.wait()
        return fake.handler(request)

    return httpx2.MockTransport(handler), asked, let_go


def test_a_thumbnail_waiting_for_immich_holds_no_connection_to_the_database(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.add_asset(taken="2024-05-01T10:00:00")
    sync(signed_in)
    asset_id = signed_in.get("/api/assets", params={"month": "2024-05"}).json()[0]["id"]
    app: Any = signed_in.app

    async def scenario() -> tuple[int, int]:
        transport, asked, let_go = blocked_transport(fake_immich)
        app.state.thumbnails = ThumbnailFetcher(FAKE_IMMICH_URL, transport)
        pool = app.state.engine.sync_engine.pool
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            base_url="http://core",
            cookies=dict(signed_in.cookies),
        ) as http:
            request = asyncio.create_task(http.get(f"/api/assets/{asset_id}/thumbnail"))
            await asyncio.wait_for(asked.wait(), 5)
            held = pool.checkedout()
            let_go.set()
            response = await request
            return held, response.status_code

    assert signed_in.portal.call(scenario) == (0, 200)  # type: ignore[union-attr]


def test_a_thumbnail_nobody_waits_for_is_not_asked_of_immich() -> None:
    calls: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.url.path)
        return httpx2.Response(200, content=b"x", headers={"content-type": "image/jpeg"})

    async def scenario() -> None:
        fetcher = ThumbnailFetcher(FAKE_IMMICH_URL, httpx2.MockTransport(handler))

        async def gone() -> bool:
            return True

        async def here() -> bool:
            return False

        try:
            with pytest.raises(Abandoned):
                await fetcher.fetch("key", uuid4(), "thumbnail", gone=gone)
            image = await fetcher.fetch("key", uuid4(), "thumbnail", gone=here)
            assert image.content == b"x"
        finally:
            await fetcher.aclose()

    asyncio.run(scenario())
    assert len(calls) == 1


def test_the_turn_is_asked_when_a_place_frees() -> None:
    """Of the requests waiting for a place, one whose asker left meanwhile is skipped when its
    turn comes, not when it was let in."""
    calls: list[str] = []
    let_go = asyncio.Event()

    async def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.url.path)
        await let_go.wait()
        return httpx2.Response(200, content=b"x", headers={"content-type": "image/jpeg"})

    async def scenario() -> list[str]:
        fetcher = ThumbnailFetcher(FAKE_IMMICH_URL, httpx2.MockTransport(handler))
        left = False

        async def gone() -> bool:
            return left

        try:
            first = [
                asyncio.create_task(fetcher.fetch("key", uuid4(), "thumbnail")) for _ in range(8)
            ]
            late = asyncio.create_task(fetcher.fetch("key", uuid4(), "thumbnail", gone=gone))
            await asyncio.sleep(0.05)
            left = True  # scrolled past while all the places were taken
            let_go.set()
            await asyncio.gather(*first)
            with pytest.raises(Abandoned):
                await late
            return calls
        finally:
            await fetcher.aclose()

    assert len(asyncio.run(scenario())) == 8
