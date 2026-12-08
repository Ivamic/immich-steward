# SPDX-License-Identifier: AGPL-3.0-or-later
"""How the thumbnails of a quick scroll load the core (not run with the tests; run by hand:
`pytest tests/bench_thumbnail_pool.py -s` with STEWARD_TEST_DATABASE_URL).

Immich is played by the fake one, `SLOTS` thumbnails at a time (the pool of the core) and
`SERVE_S` each. A browser behind HTTP/2 asks for every thumbnail near the screen at once; while
they wait, the gallery asks for its months: how long that takes tells whether the thumbnails hold
up the rest of the app (connections to the database, D-299)."""

import asyncio
import os
import statistics
import time
from typing import Any

import httpx2
from conftest import FAKE_IMMICH_URL, FakeImmich, sync
from fastapi.testclient import TestClient

from steward.immich.thumbnails import ThumbnailFetcher

SLOTS = 8
SERVE_S = float(os.environ.get("BENCH_SERVE_MS", "60")) / 1000
THUMBNAILS = int(os.environ.get("BENCH_THUMBNAILS", "150"))
PHOTOS = 200


def slow_transport(fake: FakeImmich) -> tuple[httpx2.MockTransport, dict[str, int]]:
    slots = asyncio.Semaphore(SLOTS)
    seen = {"served": 0}

    async def handler(request: httpx2.Request) -> httpx2.Response:
        async with slots:
            await asyncio.sleep(SERVE_S)
            seen["served"] += 1
            return fake.handler(request)

    return httpx2.MockTransport(handler), seen


def test_bench_thumbnails_and_the_rest(signed_in: TestClient, fake_immich: FakeImmich) -> None:
    for n in range(PHOTOS):
        fake_immich.add_asset(taken=f"2024-05-{1 + n % 28:02d}T{10 + n % 10}:00:00")
    sync(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    ids = [item["id"] for item in items][:THUMBNAILS]
    transport, seen = slow_transport(fake_immich)
    app: Any = signed_in.app
    app.state.thumbnails = ThumbnailFetcher(FAKE_IMMICH_URL, transport)
    engine = app.state.engine
    pool = engine.sync_engine.pool

    async def scenario() -> dict[str, Any]:
        cookies = dict(signed_in.cookies)
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://core", cookies=cookies
        ) as http:
            peak = 0
            waiting_peak = 0
            done = asyncio.Event()
            started = time.monotonic()

            async def watch() -> None:
                nonlocal peak, waiting_peak
                while not done.is_set():
                    peak = max(peak, pool.checkedout())
                    if time.monotonic() - started > 0.3:
                        waiting_peak = max(waiting_peak, pool.checkedout())
                    await asyncio.sleep(0.005)

            async def thumbnail(asset_id: str, version: int) -> float:
                start = time.monotonic()
                response = await http.get(
                    f"/api/assets/{asset_id}/thumbnail", params={"v": version}
                )
                assert response.status_code == 200, response.text
                return time.monotonic() - start

            async def months() -> list[float]:
                times = []
                # Once the thumbnails were let in and wait for Immich.
                await asyncio.sleep(0.3)
                for _ in range(5):
                    start = time.monotonic()
                    response = await http.get("/api/assets/months")
                    assert response.status_code == 200
                    times.append(time.monotonic() - start)
                return times

            watcher = asyncio.create_task(watch())
            thumbs, months_times = await asyncio.gather(
                asyncio.gather(*(thumbnail(i, n) for n, i in enumerate(ids))), months()
            )
            total = time.monotonic() - started
            done.set()
            await watcher
            return {
                "thumbnails": len(thumbs),
                "all_thumbnails_s": round(total, 2),
                "ideal_s": round(len(ids) / SLOTS * SERVE_S, 2),
                "thumbnail_median_s": round(statistics.median(thumbs), 2),
                "months_ms": [round(t * 1000) for t in months_times],
                "db_connections_peak": peak,
                "db_connections_while_waiting": waiting_peak,
                "served_by_immich": seen["served"],
            }

    result = signed_in.portal.call(scenario)  # type: ignore[union-attr]
    print(f"\nthumbnail pool bench ({SLOTS} slots, {SERVE_S * 1000:.0f} ms each): {result}")
