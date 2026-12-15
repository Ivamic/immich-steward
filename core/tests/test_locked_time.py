# SPDX-License-Identifier: AGPL-3.0-or-later
"""The time of a locked photo, as of any other: its camera clock read from its file, its date
kept on that clock when a location is written, and the shift of its clock written (D-322), with
the session of the folder while it is open; and the photos near a point (D-318)."""

import uuid
from datetime import datetime

from conftest import FakeImmich, run_jobs, sync
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_camera_clock import jpeg_taken
from test_locked_open import connected, open_with
from test_locked_shown import PLACE, library
from test_password_login import run_db
from test_time_fix import CLOCK, ROME, place, shown, stored
from test_time_write import CAMERA, preview, shift, write

from steward import camera_clock
from steward.models import Asset


def opened(client: TestClient, fake: FakeImmich) -> None:
    connected(client, fake)
    assert open_with(client, "123456").status_code == 200
    run_jobs(client)


def local(client: TestClient, immich_id: str) -> str:
    rows = dict(run_db(client, select(Asset.immich_id, Asset.id)).all())
    return str(rows[uuid.UUID(immich_id)])


def test_the_camera_clock_of_a_locked_photo_is_read_from_its_file(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    # Located later, without a zone: Immich moved it an hour; the file has the camera clock.
    moved = fake_immich.add_asset(
        visibility="locked",
        taken="2012-02-07T10:37:53",
        localDateTime="2012-02-07T11:37:53Z",
        exif={"make": "Maker", "model": "Old", "timeZone": "Europe/Berlin"},
    )
    fake_immich.originals[moved] = jpeg_taken("2012:02:07 10:37:53")
    fake_immich.permissions.append("asset.download")
    sync(signed_in)
    opened(signed_in, fake_immich)

    asset = stored(signed_in)[moved]
    assert asset.clock_zone == camera_clock.GPS
    assert asset.local_taken_at == datetime(2012, 2, 7, 10, 37, 53)


def test_a_location_on_a_locked_photo_keeps_its_camera_clock_in_immich(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.zone_of_place = ROME
    zoneless = fake_immich.add_asset(visibility="locked", taken=CLOCK)
    sync(signed_in)
    opened(signed_in, fake_immich)

    place(signed_in, local(signed_in, zoneless))
    run_jobs(signed_in)

    assert fake_immich.date_writes == [(zoneless, "2023-04-22T19:34:43.000+02:00")]
    assert shown(fake_immich, zoneless) == CLOCK
    assert stored(signed_in)[zoneless].clock_zone == camera_clock.WRITTEN


def test_a_closed_folder_leaves_the_date_of_a_locked_photo_for_later(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.zone_of_place = ROME
    zoneless = fake_immich.add_asset(visibility="locked", taken=CLOCK)
    sync(signed_in)
    opened(signed_in, fake_immich)
    place(signed_in, local(signed_in, zoneless))
    signed_in.post("/api/locked/close")
    run_jobs(signed_in)

    # Not written with the API key; the photo stays among the moved ones, shown when open.
    assert fake_immich.date_writes == []
    assert signed_in.get("/api/library/moved-times").json()["count"] == 0


def test_the_shift_of_the_clock_is_written_to_locked_photos_while_open(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    timeline = fake_immich.add_asset(taken=CLOCK)
    hidden = fake_immich.add_asset(visibility="locked", taken="2023-04-22T19:40:00")
    sync(signed_in)
    opened(signed_in, fake_immich)
    shift(signed_in, 3600)

    assert preview(signed_in)["count"] == 2
    signed_in.post("/api/locked/close")
    assert preview(signed_in)["count"] == 1
    assert open_with(signed_in, "123456").status_code == 200

    write(signed_in)
    assert sorted(fake_immich.date_writes) == sorted(
        [(timeline, "2023-04-22T20:34:43.000"), (hidden, "2023-04-22T20:40:00.000")]
    )
    assert stored(signed_in)[hidden].written_shift_s == 3600

    # Undone while the folder is closed: the locked one waits, written still.
    last = signed_in.get("/api/time-writes/latest", params={"camera": CAMERA}).json()
    signed_in.post("/api/locked/close")
    signed_in.post("/api/time-writes/undo", json={"batch_id": last["batch_id"]})
    run_jobs(signed_in)
    last = signed_in.get("/api/time-writes/latest", params={"camera": CAMERA}).json()
    assert (last["written"], last["undone"]) == (2, 1)
    assert last["result"]["failed"] == 1
    assert shown(fake_immich, hidden) == "2023-04-22T20:40:00"


def test_the_photos_near_a_point_take_in_the_locked_folder_while_open(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    shown_id, hidden = library(signed_in, fake_immich)
    found = signed_in.get(f"/api/nearby/{shown_id}", params=PLACE).json()
    assert [(p["asset_id"], p["locked"]) for p in found["photos"]] == [(hidden, True)]

    signed_in.post("/api/locked/close")
    assert signed_in.get(f"/api/nearby/{shown_id}", params=PLACE).json()["photos"] == []
