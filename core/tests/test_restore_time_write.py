# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dates written in Immich, the locations cleared and the partners left out, after the
database is lost and restored from a backup."""

from typing import Any

import pytest
from conftest import FakeImmich, run_jobs, sync
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from test_backup import db_call
from test_partners import add_photo, partner, partners_list  # noqa: F401
from test_time_fix import ROME, local_id, place, shown, stored
from test_time_write import CAMERA, CLOCK, DAY, laid, preview, shift, write

from steward import backup, camera_clock
from steward.models import Account, PartnerAccess, TimeWrite

WRITTEN = "2023-04-22T20:34:43"  # CLOCK plus an hour


def saved(client: TestClient) -> dict[str, Any]:
    return backup.decode(backup.encode(db_call(client, backup.export)))


def restore(client: TestClient, data: dict[str, Any]) -> backup.Report:
    async def work(db: Any) -> backup.Report:
        report = await backup.restore(db, data)
        await db.commit()
        return report

    report: backup.Report = db_call(client, work)
    return report


def lose(client: TestClient) -> None:
    """A new installation: signed in, the library read again."""

    async def work(db: Any) -> None:
        await db.execute(delete(Account))  # all of the account goes with it
        await db.commit()

    db_call(client, work)
    assert client.post("/api/auth/login", json={"api_key": "valid-key"}).status_code == 200
    sync(client, full=True)


def undo_last(client: TestClient) -> None:
    last = client.get("/api/time-writes/latest", params={"camera": CAMERA}).json()
    client.post("/api/time-writes/undo", json={"batch_id": last["batch_id"]})
    run_jobs(client)


@pytest.mark.parametrize("located", [False, True])
def test_a_date_written_is_not_shifted_again_after_a_restore(
    signed_in: TestClient, fake_immich: FakeImmich, located: bool
) -> None:
    if located:
        fake_immich.zone_of_place = ROME
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    if located:
        place(signed_in, local_id(signed_in, fake_immich, photo))
        run_jobs(signed_in)
    shift(signed_in, 3600)
    write(signed_in)
    assert shown(fake_immich, photo) == WRITTEN
    data = saved(signed_in)
    lose(signed_in)
    restore(signed_in, data)

    # The Day lays it where it was, and there is nothing to write.
    assert laid(signed_in) == [WRITTEN]
    assert preview(signed_in)["skipped"] == {"written": 1}
    # It stays so through the next sync, and a restore run again adds nothing.
    sync(signed_in, full=True)
    assert laid(signed_in) == [WRITTEN]
    assert not restore(signed_in, data).added
    # The undo is still there.
    undo_last(signed_in)
    assert shown(fake_immich, photo) == CLOCK


def test_a_date_changed_in_immich_since_is_left_alone(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    shift(signed_in, 3600)
    write(signed_in)
    data = saved(signed_in)
    fake_immich._write_date(photo, "2023-04-22T08:00:00.000")
    lose(signed_in)
    report = restore(signed_in, data)
    assert report.dates_changed == 1
    assert "camera clocks of photos" not in report.added
    asset = stored(signed_in)[photo]
    assert (asset.written_shift_s, asset.local_taken_at.isoformat()) == (
        None,
        "2023-04-22T08:00:00",
    )
    # The history came back, but an undo does not touch the date changed since.
    undo_last(signed_in)
    assert shown(fake_immich, photo) == "2023-04-22T08:00:00"


def test_written_twice_and_undone_writes_come_back(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    shift(signed_in, 3600)
    write(signed_in)
    shift(signed_in, 7200)
    write(signed_in)
    undo_last(signed_in)
    # The second write undone: Immich has the first again.
    assert shown(fake_immich, photo) == WRITTEN
    data = saved(signed_in)
    lose(signed_in)
    restore(signed_in, data)

    async def writes(db: Any) -> list[tuple[int, bool]]:
        rows = await db.scalars(select(TimeWrite).order_by(TimeWrite.created_at))
        return [(w.shift_s, w.undone_at is not None) for w in rows]

    assert db_call(signed_in, writes) == [(3600, False), (7200, True)]
    assert stored(signed_in)[photo].written_shift_s == 3600
    # From the clock of the camera, not from the time written before.
    [sample] = preview(signed_in)["samples"]
    assert sample["then"][:19] == "2023-04-22T21:34:43"


def test_a_date_put_back_on_the_clock_keeps_its_zone(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    """A location written, the date put back by `time_fix`: no shift, but the clock is told."""
    fake_immich.zone_of_place = ROME
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    place(signed_in, local_id(signed_in, fake_immich, photo))
    run_jobs(signed_in)
    before = stored(signed_in)[photo]
    assert (before.clock_zone, before.written_shift_s) == (camera_clock.WRITTEN, None)
    data = saved(signed_in)
    lose(signed_in)
    restore(signed_in, data)
    after = stored(signed_in)[photo]
    assert (after.clock_zone, after.local_taken_at) == (camera_clock.WRITTEN, before.local_taken_at)


def test_a_date_set_right_over_a_shift_written(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    shift(signed_in, 3600)
    write(signed_in)
    url = f"/api/assets/{local_id(signed_in, fake_immich, photo)}/date-mark"
    body = {"mark": "exact", "fixed_at": "2021-07-01T12:00:00"}
    assert signed_in.put(url, json=body).is_success
    data = saved(signed_in)
    lose(signed_in)
    restore(signed_in, data)
    asset = stored(signed_in)[photo]
    assert (asset.clock_zone, asset.written_shift_s) == (camera_clock.FIXED, 3600)
    assert asset.local_taken_at.isoformat() == "2021-07-01T12:00:00"
    assert not restore(signed_in, data).added
    # The mark taken back: the clock of the camera and the shift written, as before.
    url = f"/api/assets/{asset.id}/date-mark"
    assert signed_in.put(url, json={"mark": None}).is_success
    assert laid(signed_in) == [WRITTEN]
    assert preview(signed_in)["skipped"] == {"written": 1}


def test_a_backup_from_before_says_what_it_does_not_know(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    shift(signed_in, 3600)
    data = saved(signed_in)
    for name in ("clocks_known", "time_writes", "location_clears", "partners_unused"):
        del data["accounts"][0][name]
    lose(signed_in)
    report = restore(signed_in, data)
    assert report.added["camera clocks"] == 1
    assert any("shifted twice" in line for line in report.lines())
    # Without shifts there is nothing to warn of.
    data["accounts"][0]["camera_clocks"] = []
    assert not restore(signed_in, data).writes_unknown


def test_a_location_cleared_can_be_put_back_after_a_restore(
    signed_in: TestClient, fake_immich: FakeImmich, monkeypatch: pytest.MonkeyPatch
) -> None:
    from steward import locations

    monkeypatch.setattr(locations, "CLEAR_POLL_S", 0.0)
    photo = fake_immich.add_asset(taken=CLOCK)
    sync(signed_in)
    asset_id = local_id(signed_in, fake_immich, photo)
    place(signed_in, asset_id)
    point = dict(fake_immich.assets[photo]["exifInfo"])
    day = DAY["valid_from"][:10]
    cleared = signed_in.post(
        "/api/selection/location/clear", json={"ids": [asset_id], "what": "steward", "day": day}
    ).json()
    assert cleared["emptied"] == 1
    data = saved(signed_in)
    lose(signed_in)
    restore(signed_in, data)
    latest = signed_in.get("/api/selection/location/clear/latest", params={"day": day}).json()
    assert latest["batch_id"] == cleared["batch_id"]
    undone = signed_in.post(
        "/api/selection/location/clear/undo", json={"batch_id": latest["batch_id"]}
    )
    assert undone.json()["undone"] == 1
    assert fake_immich.assets[photo]["exifInfo"]["latitude"] == point["latitude"]
    detail = signed_in.get(f"/api/assets/{local_id(signed_in, fake_immich, photo)}").json()
    assert detail["can_undo"] is True


def test_a_partner_left_out_stays_so(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    partner: Any,  # noqa: F811
) -> None:
    add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    assert partners_list(signed_in)["partners"]

    async def used(db: Any, value: bool | None = None) -> bool:
        if value is not None:
            await db.execute(update(PartnerAccess).values(used=value))
            await db.commit()
        return bool(await db.scalar(select(PartnerAccess.used)))

    db_call(signed_in, lambda db: used(db, False))
    data = saved(signed_in)
    db_call(signed_in, lambda db: used(db, True))
    assert restore(signed_in, data).added["partners left out"] == 1
    assert db_call(signed_in, used) is False
