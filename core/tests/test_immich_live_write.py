# SPDX-License-Identifier: AGPL-3.0-or-later
"""Checks against a real Immich server that WRITE to it. Run them by hand after an Immich update.

Undo of a location written over an empty one relies on undocumented behaviour: Immich turns
exactly (0, 0) into "no location". If this test fails, that undo no longer works.

Needs STEWARD_TEST_IMMICH_URL, STEWARD_TEST_IMMICH_API_KEY and, as an explicit consent,
STEWARD_TEST_IMMICH_WRITE_ASSET_ID: the id of a photo of a test account that may be changed.
The photo's coordinates are restored at the end.
"""

import asyncio
import os
from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

import pytest

from steward import camera_clock, time_fix, time_write
from steward.immich import ImmichClient
from steward.immich.models import ImmichAsset
from steward.locations import CLEAR_ATTEMPTS, CLEAR_POLL_S

URL = os.environ.get("STEWARD_TEST_IMMICH_URL")
API_KEY = os.environ.get("STEWARD_TEST_IMMICH_API_KEY")
ASSET_ID = os.environ.get("STEWARD_TEST_IMMICH_WRITE_ASSET_ID")

pytestmark = pytest.mark.skipif(
    not (URL and API_KEY and ASSET_ID),
    reason="STEWARD_TEST_IMMICH_URL / _API_KEY / _WRITE_ASSET_ID are not set",
)


async def _location(client: ImmichClient, asset_id: UUID) -> tuple[float | None, float | None]:
    exif = (await client.asset(asset_id)).exif_info
    return (exif.latitude, exif.longitude) if exif else (None, None)


def test_null_island_clears_location() -> None:
    async def run() -> None:
        assert URL and API_KEY and ASSET_ID
        asset_id = UUID(ASSET_ID)
        async with ImmichClient(URL, API_KEY) as client:
            original = await _location(client, asset_id)
            try:
                await client.set_location(asset_id, 42.4247, 18.7712)
                assert await _location(client, asset_id) == (42.4247, 18.7712)

                await client.set_location(asset_id, 0.0, 0.0)
                for _ in range(CLEAR_ATTEMPTS):
                    await asyncio.sleep(CLEAR_POLL_S)
                    if await _location(client, asset_id) == (None, None):
                        break
                assert await _location(client, asset_id) == (None, None), (
                    "Immich kept (0, 0): undo over an empty location no longer works"
                )
            finally:
                latitude, longitude = original
                if latitude is not None and longitude is not None:
                    await client.set_location(asset_id, latitude, longitude)
                elif await _location(client, asset_id) != (None, None):
                    await client.set_location(asset_id, 0.0, 0.0)

    asyncio.run(run())


def _zoneless(item: ImmichAsset) -> bool:
    """No location, and the clock shown as it is: no zone, or the "UTC+0" Immich leaves after a
    date written without an offset (a photo once fixed, then put back)."""
    exif = item.exif_info
    return (
        exif is not None
        and exif.latitude is None
        and exif.date_time_original is not None
        and exif.time_zone in (None, "UTC", "UTC+0")
        and camera_clock.naive_utc(exif.date_time_original)
        == item.local_date_time.replace(tzinfo=None)
    )


def test_a_location_moves_a_photo_without_a_zone() -> None:
    """The rule of `steward.camera_clock` (D-322): a photo without a zone that gets a location
    gets the zone name of the place, its time moved by the offset there and its clock left in
    `dateTimeOriginal`. If this fails, the camera clocks Steward reads are wrong."""

    async def run() -> None:
        assert URL and API_KEY and ASSET_ID
        asset_id = UUID(ASSET_ID)
        async with ImmichClient(URL, API_KEY) as client:
            before = await client.asset(asset_id)
            exif = before.exif_info
            if not _zoneless(before):
                pytest.skip("the test photo has a zone or a location: needs one with neither")
            assert exif is not None
            clock = before.local_date_time.replace(tzinfo=None)
            try:
                await client.set_location(asset_id, 41.9028, 12.4964)  # Rome
                after = before
                for _ in range(CLEAR_ATTEMPTS):
                    await asyncio.sleep(CLEAR_POLL_S)
                    after = await client.asset(asset_id)
                    if after.exif_info and after.exif_info.time_zone:
                        break
                moved = after.exif_info
                assert moved is not None and moved.time_zone == "Europe/Rome"
                assert moved.date_time_original == exif.date_time_original
                assert moved.date_time_original is not None
                assert camera_clock.naive_utc(moved.date_time_original) == clock
                # Rome is an hour ahead of UTC in winter, two in summer.
                shift = after.local_date_time.replace(tzinfo=None) - clock
                assert shift in (timedelta(hours=1), timedelta(hours=2))
            finally:
                await client.set_location(asset_id, 0.0, 0.0)
                for _ in range(CLEAR_ATTEMPTS):
                    await asyncio.sleep(CLEAR_POLL_S)
                    if (await client.asset(asset_id)).local_date_time.replace(tzinfo=None) == clock:
                        break

    asyncio.run(run())


def test_a_date_with_the_offset_puts_the_clock_back() -> None:
    """3a of D-322 (`steward.time_fix`): after the location, the date written with the offset
    Immich took for the place; Immich shows the camera clock again, also after the location
    moves within the zone. Put back at the end: no location, the date without an offset."""

    async def run() -> None:
        assert URL and API_KEY and ASSET_ID
        asset_id = UUID(ASSET_ID)
        async with ImmichClient(URL, API_KEY) as client:
            before = await client.asset(asset_id)
            if not _zoneless(before):
                pytest.skip("the test photo has a zone or a location: needs one with neither")
            clock = before.local_date_time.replace(tzinfo=None)

            async def shown_after(check: Callable[[ImmichAsset], bool]) -> ImmichAsset:
                item = await client.asset(asset_id)
                for _ in range(CLEAR_ATTEMPTS):
                    if check(item):
                        break
                    await asyncio.sleep(CLEAR_POLL_S)
                    item = await client.asset(asset_id)
                return item

            def shown(item: ImmichAsset) -> datetime:
                return item.local_date_time.replace(tzinfo=None)

            try:
                await client.set_location(asset_id, 41.9028, 12.4964)  # Rome
                moved = await shown_after(lambda i: shown(i) != clock)
                offset = shown(moved) - clock
                assert offset in (timedelta(hours=1), timedelta(hours=2))

                await client.set_date(asset_id, time_fix.date_text(clock, offset))
                fixed = await shown_after(lambda i: shown(i) == clock)
                assert shown(fixed) == clock
                await client.set_location(asset_id, 45.4642, 9.19)  # Milan: the same zone
                await asyncio.sleep(3)
                assert shown(await client.asset(asset_id)) == clock
            finally:
                await client.set_location(asset_id, 0.0, 0.0)
                await shown_after(
                    lambda i: i.exif_info is not None and i.exif_info.latitude is None
                )
                await client.set_date(asset_id, clock.isoformat(timespec="milliseconds"))
                await shown_after(_zoneless)

    asyncio.run(run())


def test_a_shift_of_the_clock_is_written_and_put_back() -> None:
    """3b of D-322 (`steward.time_write`): the date written as the clock plus a shift, without an
    offset for a photo without a zone and with the offset of its zone once located; then put
    back as it was. Ends as it began: no location, the date without an offset."""

    async def run() -> None:
        assert URL and API_KEY and ASSET_ID
        asset_id = UUID(ASSET_ID)
        async with ImmichClient(URL, API_KEY) as client:
            before = await client.asset(asset_id)
            if not _zoneless(before):
                pytest.skip("the test photo has a zone or a location: needs one with neither")
            clock = before.local_date_time.replace(tzinfo=None)
            later = clock + timedelta(hours=1)

            async def shown_after(check: Callable[[ImmichAsset], bool]) -> ImmichAsset:
                item = await client.asset(asset_id)
                for _ in range(CLEAR_ATTEMPTS):
                    if check(item):
                        break
                    await asyncio.sleep(CLEAR_POLL_S)
                    item = await client.asset(asset_id)
                return item

            def shown(item: ImmichAsset) -> datetime:
                return item.local_date_time.replace(tzinfo=None)

            try:
                # No zone: written as it reads, shown so.
                offset = time_write._offset(before)
                await client.set_date(asset_id, time_write._text(later, offset))
                assert shown(await shown_after(lambda i: shown(i) == later)) == later
                undo = time_write._text(clock, offset)
                await client.set_date(asset_id, undo)
                assert shown(await shown_after(lambda i: shown(i) == clock)) == clock

                # Located (Rome, the clock fixed by 3a), then the shift with its offset.
                await client.set_location(asset_id, 41.9028, 12.4964)
                moved = await shown_after(lambda i: shown(i) != clock)
                zone = shown(moved) - clock
                await client.set_date(asset_id, time_fix.date_text(clock, zone))
                fixed = await shown_after(lambda i: shown(i) == clock)
                offset = time_write._offset(fixed)
                assert offset == zone
                await client.set_date(asset_id, time_write._text(later, offset))
                assert shown(await shown_after(lambda i: shown(i) == later)) == later
                await client.set_date(asset_id, time_write._text(clock, offset))
                assert shown(await shown_after(lambda i: shown(i) == clock)) == clock
            finally:
                await client.set_location(asset_id, 0.0, 0.0)
                await shown_after(
                    lambda i: i.exif_info is not None and i.exif_info.latitude is None
                )
                await client.set_date(asset_id, clock.isoformat(timespec="milliseconds"))
                await shown_after(_zoneless)

    asyncio.run(run())
