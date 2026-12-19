# SPDX-License-Identifier: AGPL-3.0-or-later
"""Writing the time of the photos in Immich with the shift of their camera clock (D-322, 3b)."""

from datetime import datetime
from typing import Any

from conftest import FakeImmich, run_jobs, sync
from fastapi.testclient import TestClient
from test_time_fix import ROME, local_id, place, shown, stored

from steward import camera_clock

CLOCK = "2023-04-22T19:34:43"
CAMERA = "Canon\x1fEOS 300D"
DAY = {"camera": CAMERA, "valid_from": "2023-04-22T00:00:00", "valid_to": "2023-04-23T00:00:00"}


def shift(client: TestClient, shift_s: int) -> None:
    response = client.post(
        "/api/clocks",
        json={
            "camera": CAMERA,
            "shift_s": shift_s,
            "valid_from": DAY["valid_from"],
            "valid_to": DAY["valid_to"],
        },
    )
    assert response.status_code in (200, 201), response.text


def preview(client: TestClient) -> Any:
    response = client.post("/api/time-writes/preview", json=DAY)
    assert response.status_code == 200, response.text
    return response.json()


def write(client: TestClient) -> Any:
    response = client.post("/api/time-writes", json=DAY)
    assert response.status_code == 200, response.text
    run_jobs(client)
    return response.json()


def laid(client: TestClient) -> list[str]:
    day = client.get("/api/day/2023-04-22").json()
    return [p["time"][:19] for p in day["photos"]]


def test_the_time_is_written_with_the_shift_and_undone(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    shift(signed_in, 3600)

    seen = preview(signed_in)
    assert seen["count"] == 1
    assert seen["days"] == [{"day": "2023-04-22", "count": 1}]
    assert [(s["now"][:19], s["then"][:19]) for s in seen["samples"]] == [
        (CLOCK, "2023-04-22T20:34:43")
    ]
    assert fake_immich.date_writes == []

    queued = write(signed_in)
    assert queued["queued"] == 1
    # No zone in Immich: written as it reads.
    assert fake_immich.date_writes == [(photo, "2023-04-22T20:34:43.000")]
    assert shown(fake_immich, photo) == "2023-04-22T20:34:43"
    asset = stored(signed_in)[photo]
    assert asset.local_taken_at == datetime.fromisoformat(CLOCK)
    assert (asset.written_shift_s, asset.clock_zone) == (3600, camera_clock.WRITTEN)
    # The Day lays it as before; a sync keeps the camera clock; written once.
    assert laid(signed_in) == ["2023-04-22T20:34:43"]
    sync(signed_in, full=True)
    assert stored(signed_in)[photo].local_taken_at == datetime.fromisoformat(CLOCK)
    assert laid(signed_in) == ["2023-04-22T20:34:43"]
    assert preview(signed_in)["skipped"] == {"written": 1}

    last = signed_in.get("/api/time-writes/latest", params={"camera": CAMERA}).json()
    assert (last["written"], last["undone"], last["working"]) == (1, 0, None)
    assert last["result"]["written"] == 1

    detail = signed_in.get(f"/api/assets/{local_id(signed_in, fake_immich, photo)}").json()
    assert detail["written_shift_s"] == 3600
    assert detail["time_write_id"] is not None

    undone = signed_in.post("/api/time-writes/undo", json={"batch_id": last["batch_id"]})
    assert undone.json()["queued"] == 1
    run_jobs(signed_in)
    assert fake_immich.date_writes[-1] == (photo, "2023-04-22T19:34:43.000")
    assert shown(fake_immich, photo) == CLOCK
    asset = stored(signed_in)[photo]
    assert (asset.written_shift_s, asset.local_taken_at) == (None, datetime.fromisoformat(CLOCK))
    last = signed_in.get("/api/time-writes/latest", params={"camera": CAMERA}).json()
    assert (last["undone"], last["action"]) == (1, "undo")
    assert preview(signed_in)["count"] == 1


def test_a_shift_changed_after_a_write_is_written_from_the_camera_clock(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    shift(signed_in, 3600)
    write(signed_in)
    assert shown(fake_immich, photo) == "2023-04-22T20:34:43"

    # The new shift goes from the clock, not from the time written before.
    shift(signed_in, 3600 + 300)
    assert preview(signed_in)["count"] == 1
    write(signed_in)
    assert fake_immich.date_writes[-1] == (photo, "2023-04-22T20:39:43.000")
    assert stored(signed_in)[photo].local_taken_at == datetime.fromisoformat(CLOCK)
    sync(signed_in, full=True)
    assert laid(signed_in) == ["2023-04-22T20:39:43"]

    shift(signed_in, -1800)
    write(signed_in)
    assert shown(fake_immich, photo) == "2023-04-22T19:04:43"
    assert preview(signed_in)["skipped"] == {"written": 1}


def test_a_located_photo_keeps_its_zone_and_a_location_after_keeps_the_shift(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.zone_of_place = ROME
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    place(signed_in, local_id(signed_in, fake_immich, photo))
    run_jobs(signed_in)
    assert shown(fake_immich, photo) == CLOCK
    shift(signed_in, 3600)

    write(signed_in)
    assert fake_immich.date_writes[-1] == (photo, "2023-04-22T20:34:43.000+02:00")
    assert shown(fake_immich, photo) == "2023-04-22T20:34:43"
    # Written again with another shift: from the clock, with the zone of the place.
    shift(signed_in, 7200)
    write(signed_in)
    assert fake_immich.date_writes[-1] == (photo, "2023-04-22T21:34:43.000+02:00")
    shift(signed_in, 3600)
    write(signed_in)
    assert shown(fake_immich, photo) == "2023-04-22T20:34:43"

    # Placed again: Immich shows the time written, and Steward leaves it so.
    writes = len(fake_immich.date_writes)
    response = signed_in.put(
        f"/api/assets/{local_id(signed_in, fake_immich, photo)}/location",
        json={"latitude": 45.4, "longitude": 9.2},
    )
    assert response.status_code == 200
    run_jobs(signed_in)
    assert len(fake_immich.date_writes) == writes
    assert shown(fake_immich, photo) == "2023-04-22T20:34:43"
    assert stored(signed_in)[photo].local_taken_at == datetime.fromisoformat(CLOCK)


def test_videos_and_dates_changed_in_immich_are_left_alone(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    photo = fake_immich.add_asset(taken=CLOCK)
    fake_immich.add_asset(taken="2023-04-22T10:00:00", type="VIDEO")
    edited = fake_immich.add_asset(taken="2023-04-22T11:00:00")
    sync(signed_in)
    shift(signed_in, -600)
    assert preview(signed_in)["skipped"] == {"videos": 1}
    # Changed in Immich after Steward saw it: not written over.
    fake_immich.assets[edited]["exifInfo"]["dateTimeOriginal"] = "2023-04-22T08:00:00+00:00"

    write(signed_in)
    assert [w[0] for w in fake_immich.date_writes] == [photo]
    last = signed_in.get("/api/time-writes/latest", params={"camera": CAMERA}).json()
    assert last["result"] == {"total": 2, "written": 1, "changed": 1, "failed": 0}

    # Changed in Immich after the write: the undo leaves it.
    fake_immich.assets[photo]["exifInfo"]["dateTimeOriginal"] = "2023-04-22T07:00:00+00:00"
    signed_in.post("/api/time-writes/undo", json={"batch_id": last["batch_id"]})
    run_jobs(signed_in)
    assert len(fake_immich.date_writes) == 1
    last = signed_in.get("/api/time-writes/latest", params={"camera": CAMERA}).json()
    assert last["result"]["changed"] == 1


def test_a_date_set_right_is_written_by_its_button_and_undone(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    asset_id = local_id(signed_in, fake_immich, photo)
    # A date to the month is not written: no day to write.
    signed_in.put(
        f"/api/assets/{asset_id}/date-mark",
        json={"mark": "month", "fixed_at": "2021-07-01T00:00:00"},
    )
    detail = signed_in.get(f"/api/assets/{asset_id}").json()
    assert detail["date_fixed_writable"] is False
    assert signed_in.post(f"/api/assets/{asset_id}/date-fixed/write").status_code == 409

    signed_in.put(
        f"/api/assets/{asset_id}/date-mark",
        json={"mark": "exact", "fixed_at": "2021-07-03T08:15:00"},
    )
    assert signed_in.get(f"/api/assets/{asset_id}").json()["date_fixed_writable"] is True
    response = signed_in.post(f"/api/assets/{asset_id}/date-fixed/write")
    assert response.status_code == 200, response.text
    run_jobs(signed_in)
    assert fake_immich.date_writes == [(photo, "2021-07-03T08:15:00.000")]
    asset = stored(signed_in)[photo]
    # Set right still, now in Immich too; no shift of a clock written.
    assert (asset.clock_zone, asset.written_shift_s) == (camera_clock.FIXED, None)
    detail = signed_in.get(f"/api/assets/{asset_id}").json()
    assert detail["date_fixed_writable"] is False
    assert detail["time_write_id"] is not None
    # Not a write of the camera on the Day.
    assert signed_in.get("/api/time-writes/latest", params={"camera": CAMERA}).json() is None
    sync(signed_in, full=True)
    assert stored(signed_in)[photo].local_taken_at == datetime(2021, 7, 3, 8, 15)

    # Undone: Immich has its date back; Steward keeps the date set right.
    signed_in.post("/api/time-writes/undo", json={"write_id": detail["time_write_id"]})
    run_jobs(signed_in)
    assert shown(fake_immich, photo) == CLOCK
    asset = stored(signed_in)[photo]
    assert (asset.clock_zone, asset.local_taken_at) == (
        camera_clock.FIXED,
        datetime(2021, 7, 3, 8, 15),
    )
    assert signed_in.get(f"/api/assets/{asset_id}").json()["date_fixed_writable"] is True
