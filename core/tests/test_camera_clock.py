# SPDX-License-Identifier: AGPL-3.0-or-later
"""The camera clock apart from the time Immich shows (D-322)."""

import io
from datetime import datetime
from typing import Any

from conftest import FakeImmich, sync
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from steward import camera_clock
from steward.models import Asset

# A photo taken at 19:34 by a camera that writes no zone, as Immich has it before and after it
# gets a location in Rome: moved by two hours, its clock left in `dateTimeOriginal`.
CLOCK = "2023-04-22T19:34:43"
MOVED = "2023-04-22T21:34:43"


def stored(client: TestClient) -> dict[str, Asset]:
    async def query() -> dict[str, Asset]:
        async with client.app.state.sessionmaker() as db:  # type: ignore[attr-defined]
            rows = await db.scalars(select(Asset))
            return {str(a.immich_id): a for a in rows}

    return client.portal.call(query)  # type: ignore[union-attr]


def locate(fake: FakeImmich, asset_id: str, zone: str, shown: str) -> None:
    """As Immich has a photo after it got a location: a zone name, maybe another time."""
    fake.assets[asset_id]["exifInfo"] |= {"timeZone": zone, "latitude": 41.9, "longitude": 12.5}
    fake.assets[asset_id]["localDateTime"] = shown + "Z"
    fake.assets[asset_id]["updatedAt"] = "2099-01-01T00:00:00Z"


def photo(fake: FakeImmich, model: str, zone: str | None = None, **fields: Any) -> str:
    exif = {"make": "Maker", "model": model} | ({"timeZone": zone} if zone else {})
    return fake.add_asset(exif=exif, **fields)


def test_a_photo_moved_by_immich_keeps_its_clock(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    moved = photo(fake_immich, "Cam", taken=CLOCK)
    sync(signed_in)
    assert stored(signed_in)[moved].clock_zone == camera_clock.NONE

    locate(fake_immich, moved, "Europe/Rome", MOVED)
    sync(signed_in, full=False)

    asset = stored(signed_in)[moved]
    assert asset.clock_zone == camera_clock.GPS
    assert asset.local_taken_at == datetime.fromisoformat(CLOCK)
    assert asset.immich_local_at == datetime.fromisoformat(MOVED)

    # Still known by the next syncs, while `dateTimeOriginal` stays.
    sync(signed_in, full=True)
    assert stored(signed_in)[moved].local_taken_at == datetime.fromisoformat(CLOCK)


def test_a_zone_from_the_file_keeps_the_time_immich_shows(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    # A phone writes its offset: Immich shows the time right, and may name the zone later.
    phone = photo(
        fake_immich,
        "Phone",
        taken="2026-07-03T10:44:26",
        localDateTime="2026-07-03T12:44:26Z",
        zone="UTC+2",
    )
    sync(signed_in)
    assert stored(signed_in)[phone].clock_zone == camera_clock.FILE

    locate(fake_immich, phone, "Europe/Podgorica", "2026-07-03T12:44:26")
    sync(signed_in, full=False)

    asset = stored(signed_in)[phone]
    assert asset.clock_zone == camera_clock.FILE
    assert asset.local_taken_at == datetime(2026, 7, 3, 12, 44, 26)


def jpeg_taken(clock: str) -> bytes:
    """A JPEG whose EXIF says it was taken at `clock` (no zone)."""
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = clock
    out = io.BytesIO()
    Image.new("RGB", (8, 8)).save(out, "JPEG", exif=exif.tobytes())
    return out.getvalue()


def test_a_photo_first_seen_with_a_zone_name_is_told_by_its_file(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    # Located later, without a zone: moved. The file has the clock of `dateTimeOriginal`.
    moved = photo(
        fake_immich,
        "Old",
        "Europe/Berlin",
        taken="2012-02-07T10:37:53",
        localDateTime="2012-02-07T11:37:53Z",
    )
    # Located in its file: Immich worked the time out right. Its file has the time it shows.
    right = photo(
        fake_immich,
        "Old",
        "Europe/Paris",
        taken="2013-01-24T20:14:02",
        localDateTime="2013-01-24T21:14:02Z",
    )
    # Its date changed in Immich: the file tells neither.
    edited = photo(
        fake_immich,
        "Old",
        "Europe/Paris",
        taken="2013-01-25T08:00:00",
        localDateTime="2013-01-25T09:00:00Z",
    )
    fake_immich.originals[moved] = jpeg_taken("2012:02:07 10:37:53")
    fake_immich.originals[right] = jpeg_taken("2013:01:24 21:14:02")
    fake_immich.originals[edited] = jpeg_taken("2010:05:05 05:05:05")

    # Without asset.download nothing is read: the time Immich shows, until the key may.
    sync(signed_in)
    assets = stored(signed_in)
    assert {assets[i].clock_zone for i in (moved, right, edited)} == {None}
    assert assets[moved].local_taken_at == datetime(2012, 2, 7, 11, 37, 53)

    fake_immich.permissions.append("asset.download")
    sync(signed_in, full=False)
    assets = stored(signed_in)
    assert assets[moved].clock_zone == camera_clock.GPS
    assert assets[moved].local_taken_at == datetime(2012, 2, 7, 10, 37, 53)
    assert assets[right].clock_zone == camera_clock.FILE
    assert assets[right].local_taken_at == datetime(2013, 1, 24, 21, 14, 2)
    assert assets[edited].clock_zone == camera_clock.UNKNOWN
    assert assets[edited].local_taken_at == datetime(2013, 1, 25, 9, 0)

    # Read once: the next syncs keep what the files told.
    fake_immich.originals.clear()
    sync(signed_in, full=True)
    assert stored(signed_in)[moved].local_taken_at == datetime(2012, 2, 7, 10, 37, 53)
    assert stored(signed_in)[edited].clock_zone == camera_clock.UNKNOWN


def test_clock_in_file_reads_a_heic_too() -> None:
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = "2026:07:03 18:41:05"
    # As in a HEIC: the EXIF item somewhere after the boxes, after a 4-byte offset.
    head = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 300 + b"\x00\x00\x00\x06Exif\x00\x00"
    head += exif.tobytes()[6:] if exif.tobytes().startswith(b"Exif") else exif.tobytes()
    assert camera_clock.clock_in_file(head) == datetime(2026, 7, 3, 18, 41, 5)
    assert camera_clock.clock_in_file(b"no exif here") is None
    assert camera_clock.clock_in_file(jpeg_taken("2012:02:07 10:37:53")) == datetime(
        2012, 2, 7, 10, 37, 53
    )


def test_the_clock_in_the_name_of_the_file_tells(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    moved = photo(
        fake_immich,
        "Lone",
        taken="2022-10-16T16:21:44",
        localDateTime="2022-10-16T19:21:44Z",
        originalFileName="IMG_20221016_162144.jpg",
        zone="Europe/Istanbul",
    )
    right = photo(
        fake_immich,
        "Lone",
        taken="2018-02-02T15:48:13",
        localDateTime="2018-02-02T18:48:13Z",
        originalFileName="IMG_20180202_184813.jpg",
        zone="Europe/Moscow",
    )
    sync(signed_in)

    assets = stored(signed_in)
    assert assets[moved].clock_zone == camera_clock.GPS
    assert assets[moved].local_taken_at == datetime(2022, 10, 16, 16, 21, 44)
    assert assets[right].clock_zone == camera_clock.FILE
    assert assets[right].local_taken_at == datetime(2018, 2, 2, 18, 48, 13)


def test_kind_and_names() -> None:
    noon = datetime(2024, 1, 1, 12)
    assert camera_clock.kind(None, noon, None) == camera_clock.NONE
    assert camera_clock.kind("UTC", noon, None) == camera_clock.FILE
    assert camera_clock.kind("UTC-03:30", noon, None) == camera_clock.FILE
    assert camera_clock.kind("Europe/London", noon, noon) == camera_clock.SAME
    assert camera_clock.kind("Europe/Rome", noon, datetime(2024, 1, 1, 11)) is None
    assert camera_clock.clock_in_name("20170330_135629.jpg") == datetime(2017, 3, 30, 13, 56, 29)
    assert camera_clock.clock_in_name("IMG-20170330-WA0001.jpg") is None
    assert camera_clock.clock_in_name("IMG_3617.JPG") is None
