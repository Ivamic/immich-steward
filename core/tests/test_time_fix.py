# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keeping the time Immich shows on the camera clock when a location is written (D-322, 3a)."""

from datetime import datetime
from typing import Any

from conftest import FakeImmich, run_jobs, sync
from fastapi.testclient import TestClient
from sqlalchemy import select

from steward import camera_clock
from steward.models import Asset

ROME = ("Europe/Rome", 7200)
CLOCK = "2023-04-22T19:34:43"


def stored(client: TestClient) -> dict[str, Asset]:
    async def query() -> dict[str, Asset]:
        async with client.app.state.sessionmaker() as db:  # type: ignore[attr-defined]
            return {str(a.immich_id): a for a in await db.scalars(select(Asset))}

    return client.portal.call(query)  # type: ignore[union-attr]


def local_id(client: TestClient, fake: FakeImmich, immich_id: str) -> str:
    name = fake.assets[immich_id]["originalFileName"]
    items = client.get("/api/assets", params={"month": "2023-04"}).json()
    return str(next(item["id"] for item in items if item["file_name"] == name))


def shown(fake: FakeImmich, immich_id: str) -> str:
    value: str = fake.assets[immich_id]["localDateTime"]
    return value[:19]


def place(client: TestClient, asset_id: str) -> Any:
    response = client.put(
        f"/api/assets/{asset_id}/location", json={"latitude": 41.9, "longitude": 12.5}
    )
    assert response.status_code == 200, response.text
    return response


def test_a_location_written_keeps_the_camera_clock_in_immich(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.zone_of_place = ROME
    zoneless = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)

    place(signed_in, local_id(signed_in, fake_immich, zoneless))
    run_jobs(signed_in)

    # Moved by Immich to the zone of Rome, then written back with its offset.
    assert fake_immich.date_writes == [(zoneless, "2023-04-22T19:34:43.000+02:00")]
    assert shown(fake_immich, zoneless) == CLOCK
    asset = stored(signed_in)[zoneless]
    assert asset.clock_zone == camera_clock.WRITTEN
    assert asset.local_taken_at == datetime.fromisoformat(CLOCK)
    # The next syncs keep it so; its moment is not taken as known.
    sync(signed_in, full=True)
    asset = stored(signed_in)[zoneless]
    assert (asset.clock_zone, asset.local_taken_at) == (
        camera_clock.WRITTEN,
        datetime.fromisoformat(CLOCK),
    )
    assert camera_clock.moment(asset.clock_zone, asset.taken_at) is None

    # The location undone: Immich reads the offset written as a zone of the file, Steward not.
    assert (
        signed_in.post(
            f"/api/assets/{local_id(signed_in, fake_immich, zoneless)}/location/undo"
        ).status_code
        == 200
    )
    fake_immich.assets[zoneless]["exifInfo"]["timeZone"] = "UTC+2"
    fake_immich.assets[zoneless]["updatedAt"] = "2099-01-02T00:00:00Z"
    run_jobs(signed_in)
    sync(signed_in, full=False)
    asset = stored(signed_in)[zoneless]
    assert (asset.clock_zone, asset.local_taken_at) == (
        camera_clock.WRITTEN,
        datetime.fromisoformat(CLOCK),
    )
    assert len(fake_immich.date_writes) == 1


def test_a_photo_with_its_zone_and_one_changed_in_immich_are_left_alone(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.zone_of_place = ROME
    phone = fake_immich.add_asset(
        taken="2023-04-22T17:34:43",
        localDateTime="2023-04-22T19:34:43Z",
        exif={"make": "Apple", "model": "iPhone", "timeZone": "UTC+2"},
    )
    edited = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    # Its date changed in Immich after Steward saw it.
    fake_immich.assets[edited]["exifInfo"]["dateTimeOriginal"] = "2023-04-22T10:00:00+00:00"

    for photo in (phone, edited):
        place(signed_in, local_id(signed_in, fake_immich, photo))
    run_jobs(signed_in)

    assert fake_immich.date_writes == []


def test_photos_moved_before_are_fixed_from_the_list(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.zone_of_place = ROME
    moved = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    # Located in Immich itself: moved.
    fake_immich.assets[moved]["exifInfo"] |= {"latitude": 41.9, "longitude": 12.5}
    fake_immich._take_zone(fake_immich.assets[moved])
    fake_immich.assets[moved]["updatedAt"] = "2099-01-01T00:00:00Z"
    sync(signed_in, full=False)

    listed = signed_in.get("/api/library/moved-times").json()
    assert listed["count"] == 1
    [photo] = listed["photos"]
    assert (photo["clock"], photo["shown"]) == (CLOCK, "2023-04-22T21:34:43")

    assert signed_in.post("/api/library/moved-times/fix").json() == {"queued": 1}
    assert signed_in.get("/api/library/moved-times").json()["fixing"] is True
    run_jobs(signed_in)

    assert shown(fake_immich, moved) == CLOCK
    after = signed_in.get("/api/library/moved-times").json()
    assert (after["count"], after["fixing"]) == (0, False)
    assert after["last"]["fixed"] == 1
