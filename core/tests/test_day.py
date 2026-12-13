# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Day on the map and the clocks of the cameras (D-319)."""

import uuid
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from conftest import FakeImmich, sync
from fastapi.testclient import TestClient
from sqlalchemy import update
from test_partners import add_photo, partner, partners_list, select_account  # noqa: F401
from test_worker_api import db_call

from steward.clocks import Period
from steward.day import DayPhoto, cuts, file_key, merge_copies
from steward.models import Asset, CameraClock

PHONE = {"make": "Apple", "model": "iPhone 15 Pro Max"}
CANON = {"make": "Canon", "model": "Canon EOS 600D"}
CANON_ID = "Canon\x1fCanon EOS 600D"
# Three places of the day, about 1.1 km apart from north to south.
A = {"latitude": 35.00, "longitude": 139.0}
B = {"latitude": 35.01, "longitude": 139.0}
C = {"latitude": 35.02, "longitude": 139.0}
# The Canon is 67 minutes fast.
FAST_S = 67 * 60

Library = dict[str, str]


@pytest.fixture
def library(signed_in: TestClient, fake_immich: FakeImmich) -> Library:
    def add(
        name: str, taken: str, camera: dict[str, str], place: dict[str, float] | None = None
    ) -> None:
        fake_immich.add_asset(taken=taken, originalFileName=name, exif=camera | (place or {}))

    add("PHONE_1.HEIC", "2024-05-14T09:00:00", PHONE, A)
    add("PHONE_2.HEIC", "2024-05-14T11:00:00", PHONE, B)
    add("PHONE_3.HEIC", "2024-05-14T13:00:00", PHONE, C)
    # The evening before: in the overlap; earlier, not.
    add("PHONE_0.HEIC", "2024-05-13T22:00:00", PHONE, A)
    add("PHONE_00.HEIC", "2024-05-13T20:00:00", PHONE, A)
    # At 10:00 by the phone, half way from A to B.
    add("IMG_0050.JPG", "2024-05-14T11:07:00", CANON)
    # Two copies of one file, three hours apart, one with a location.
    add("IMG_0100.JPG", "2024-05-14T12:07:00", CANON, B)
    add("IMG_0100_.jpg", "2024-05-14T09:07:00", CANON)
    # The clock set back between two shots: the numbers go on, the time goes back.
    add("IMG_0200.JPG", "2024-05-14T15:00:00", CANON)
    add("IMG_0201.JPG", "2024-05-14T14:10:00", CANON)
    # After midnight, by the clock.
    add("IMG_0300.JPG", "2024-05-15T01:30:00", CANON)
    # Days before, without a location.
    add("IMG_0010.JPG", "2024-05-10T12:00:00", CANON)
    sync(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    return {item["file_name"]: item["id"] for item in items}


def day(client: TestClient, which: str = "2024-05-14") -> dict[str, Any]:
    response = client.get(f"/api/day/{which}")
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


def photos(found: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {p["file_name"]: p for p in found["photos"]}


def suggestion(found: dict[str, Any], asset_id: str) -> dict[str, Any]:
    return next(s for s in found["suggestions"] if s["asset_id"] == asset_id)


PHONE_ID = "Apple\x1fiPhone 15 Pro Max"


def go_along(
    client: TestClient, on: bool = True, way: str = PHONE_ID, owner: str | None = None
) -> None:
    """The Canon went along the way of the phone that day (D-336)."""
    owner = owner or day(client)["cameras"][0]["owner_id"]
    response = client.put(
        "/api/day/2024-05-14/ways",
        json={"owner_id": owner, "way_camera": way, "camera": CANON_ID, "on": on},
    )
    assert response.status_code == 204, response.text


def shift(
    client: TestClient,
    valid_from: str | None,
    valid_to: str | None,
    shift_s: int,
    **more: Any,
) -> list[Any]:
    response = client.post(
        "/api/clocks",
        json={
            "camera": CANON_ID,
            "valid_from": valid_from,
            "valid_to": valid_to,
            "shift_s": shift_s,
        }
        | more,
    )
    assert response.status_code == 200, response.text
    periods: list[Any] = response.json()
    return periods


def test_the_day_with_the_evening_before_and_the_morning_after(
    signed_in: TestClient, library: Library
) -> None:
    found = day(signed_in)
    shown = photos(found)

    assert (found["start"], found["end"]) == ("2024-05-13T21:00:00", "2024-05-15T03:00:00")
    assert "PHONE_00.HEIC" not in shown
    assert shown["PHONE_0.HEIC"]["overlap"] is True
    assert shown["IMG_0300.JPG"]["overlap"] is True
    assert shown["PHONE_1.HEIC"]["overlap"] is False
    assert shown["PHONE_1.HEIC"]["place"] == "camera"
    # Both have locations (a copy of the Canon has): by the number of photos.
    assert [(c["label"], c["located"]) for c in found["cameras"]] == [
        ("Canon EOS 600D", 1),
        ("Apple iPhone 15 Pro Max", 4),
    ]
    assert (found["previous"], found["next"]) == ("2024-05-13", "2024-05-15")
    assert (found["previous_unlocated"], found["next_unlocated"]) == ("2024-05-10", "2024-05-15")


def test_copies_of_a_file_hours_apart_are_one_photo(
    signed_in: TestClient, library: Library
) -> None:
    shown = photos(day(signed_in))

    assert "IMG_0100_.jpg" not in shown
    assert shown["IMG_0100.JPG"]["copies"] == [library["IMG_0100_.jpg"]]
    assert shown["IMG_0100.JPG"]["latitude"] == pytest.approx(B["latitude"])


def test_a_shift_lays_the_camera_on_the_time_of_the_day(
    signed_in: TestClient, library: Library
) -> None:
    photo = library["IMG_0050.JPG"]
    go_along(signed_in)
    # By its clock, 7 minutes after the phone was at B.
    before = suggestion(day(signed_in), photo)
    assert before["before"] == library["PHONE_2.HEIC"]

    periods = shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)
    found = day(signed_in)

    shown = photos(found)["IMG_0050.JPG"]
    assert (shown["clock"], shown["time"], shown["shift_s"]) == (
        "2024-05-14T11:07:00",
        "2024-05-14T10:00:00",
        -FAST_S,
    )
    assert shown["period_id"] == periods[0]["id"]
    after = suggestion(found, photo)
    # After it: at B at 11:00, by the phone and (lined up now) by the Canon itself.
    assert after["before"] == library["PHONE_1.HEIC"]
    assert after["after"] in (library["PHONE_2.HEIC"], library["IMG_0100.JPG"])
    assert after["latitude"] == pytest.approx(35.005, abs=1e-6)
    canon = next(c for c in found["cameras"] if c["camera"] == CANON_ID)
    assert [p["shift_s"] for p in canon["periods"]] == [-FAST_S]
    assert canon["carry"] is None
    # Past the end of the period, the clock as it is.
    assert photos(found)["IMG_0300.JPG"]["shift_s"] == 0


def test_the_shift_of_a_day_near_is_offered(signed_in: TestClient, library: Library) -> None:
    shift(signed_in, "2024-05-13T00:00:00", "2024-05-14T00:00:00", -FAST_S)

    canon = next(c for c in day(signed_in)["cameras"] if c["camera"] == CANON_ID)

    assert canon["periods"] == []
    assert canon["carry"]["period"]["shift_s"] == -FAST_S
    assert canon["carry"]["days"] == 1
    # Its last photo before the day was on the 10th: three days without one.
    assert canon["carry"]["idle_days"] == 3


def test_the_shift_after_a_shelf_is_offered_with_a_word(
    signed_in: TestClient, library: Library
) -> None:
    # The period ends with the photo of the 10th; nothing until the 14th.
    shift(signed_in, "2024-05-10T00:00:00", "2024-05-11T00:00:00", -FAST_S)

    canon = next(c for c in day(signed_in)["cameras"] if c["camera"] == CANON_ID)

    assert (canon["carry"]["days"], canon["carry"]["idle_days"]) == (3, 3)


def test_the_clock_set_back_is_a_place_to_cut(signed_in: TestClient, library: Library) -> None:
    found = day(signed_in)

    assert found["cuts"] == [
        {
            "owner_id": found["cameras"][0]["owner_id"],
            "camera": CANON_ID,
            "before": library["IMG_0200.JPG"],
            "after": library["IMG_0201.JPG"],
            "step_s": -50 * 60.0,
        }
    ]


def test_a_new_period_cuts_the_older(signed_in: TestClient) -> None:
    shift(signed_in, "2024-05-01T00:00:00", "2024-06-01T00:00:00", 100)
    periods = shift(signed_in, "2024-05-10T00:00:00", "2024-05-20T00:00:00", 200)

    assert [(p["valid_from"], p["valid_to"], p["shift_s"]) for p in periods] == [
        ("2024-05-01T00:00:00", "2024-05-10T00:00:00", 100),
        ("2024-05-10T00:00:00", "2024-05-20T00:00:00", 200),
        ("2024-05-20T00:00:00", "2024-06-01T00:00:00", 100),
    ]
    # Over all of them: one left.
    periods = shift(signed_in, "2024-04-01T00:00:00", "2024-07-01T00:00:00", 300)
    assert [p["shift_s"] for p in periods] == [300]

    assert signed_in.delete(f"/api/clocks/{periods[0]['id']}").status_code == 204
    assert signed_in.get("/api/clocks").json() == []
    assert signed_in.delete(f"/api/clocks/{periods[0]['id']}").status_code == 404
    empty = signed_in.post(
        "/api/clocks",
        json={
            "camera": CANON_ID,
            "valid_from": "2024-05-02T00:00:00",
            "valid_to": "2024-05-01T00:00:00",
            "shift_s": 1,
        },
    )
    assert (empty.status_code, empty.json()["code"]) == (422, "clock_period_invalid")
    drifting = signed_in.post(
        "/api/clocks", json={"camera": CANON_ID, "shift_s": 1, "drift_s_per_day": 5}
    )
    assert (drifting.status_code, drifting.json()["params"]["reason"]) == (
        422,
        "a drift needs a start",
    )


def test_a_clock_that_goes_off_day_by_day(signed_in: TestClient, library: Library) -> None:
    # Right on the 4th, a minute slow a week since (the shift grows by 60/7 s a day).
    drift = 60 / 7
    periods = shift(signed_in, "2024-05-04T00:00:00", None, 0, drift_s_per_day=drift)
    assert periods[0]["drift_s_per_day"] == pytest.approx(drift)

    shown = photos(day(signed_in))["IMG_0050.JPG"]
    # 10 days and 11 h since: 89.6 s.
    assert shown["shift_s"] == 90

    # A period from the 14th on, of its own: what is left before keeps its drift.
    periods = shift(signed_in, "2024-05-14T00:00:00", None, -FAST_S)
    assert [(p["valid_to"], p["shift_s"], p["drift_s_per_day"]) for p in periods] == [
        ("2024-05-14T00:00:00", 0, pytest.approx(drift)),
        (None, -FAST_S, 0),
    ]
    # One inside it: the part after it starts later, its shift that much further.
    periods = shift(signed_in, "2024-05-07T00:00:00", "2024-05-11T00:00:00", 5)
    assert [(p["valid_from"], p["shift_s"]) for p in periods] == [
        ("2024-05-04T00:00:00", 0),
        ("2024-05-07T00:00:00", 5),
        ("2024-05-11T00:00:00", 60),
        ("2024-05-14T00:00:00", -FAST_S),
    ]


def test_the_way_back_of_a_drifting_shift() -> None:
    start = datetime(2024, 5, 4)
    period = Period(
        id=uuid.uuid4(),
        account_id=uuid.uuid4(),
        owner_id=uuid.uuid4(),
        camera=CANON_ID,
        valid_from=start,
        valid_to=None,
        shift_s=-4000,
        drift_s_per_day=-30.0,
        relative_to=None,
        source="manual",
    )
    clock = datetime(2024, 5, 24, 13, 0)
    laid = clock + timedelta(seconds=period.shift_at(clock))

    assert period.shift_at(clock) == -4000 - 30 * 20 - 16
    assert abs((period.clock_for(laid) - clock).total_seconds()) < 1


def _partner_canon(
    client: TestClient, fake: FakeImmich, owner: UUID, name: str, taken: str, located: bool = True
) -> str:
    """A photo of the Canon of a partner (the same model as the account's), with a location or
    without."""
    photo = add_photo(client, fake, owner, name, taken=taken)

    async def work(db: Any) -> None:
        await db.execute(
            update(Asset)
            .where(Asset.id == UUID(photo))
            .values(camera_make=CANON["make"], camera_model=CANON["model"])
            .values({} if located else {"latitude": None, "longitude": None})
        )
        await db.commit()

    db_call(client, work)
    return photo


def _owner_sets(client: TestClient, owner: UUID, shift_s: int) -> None:
    """The partner set a shift for their Canon, in their own account."""

    async def work(db: Any) -> None:
        account = await db.scalar(select_account(owner))
        db.add(
            CameraClock(
                account_id=account.id,
                owner_id=account.id,
                camera=CANON_ID,
                valid_from=None,
                valid_to=None,
                shift_s=shift_s,
                source="manual",
            )
        )
        await db.commit()

    db_call(client, work)


def test_a_partners_camera_is_their_own_clock(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,
    partner: UUID,  # noqa: F811
) -> None:
    _partner_canon(signed_in, fake_immich, partner, "IMG_7000.JPG", "2024-05-14T12:00:00")
    partners_list(signed_in)
    month = signed_in.get("/api/day/month/2024-05").json()
    # A partner's photo without a location tells nothing on the Day, nor in its calendar.
    _partner_canon(
        signed_in, fake_immich, partner, "IMG_7001.JPG", "2024-05-14T12:30:00", located=False
    )
    assert "IMG_7001.JPG" not in photos(day(signed_in))
    assert signed_in.get("/api/day/month/2024-05").json() == month
    # The account's Canon is fast; it says nothing of the partner's.
    shift(signed_in, None, None, -FAST_S)
    _owner_sets(signed_in, partner, 600)

    found = day(signed_in)
    theirs = photos(found)["IMG_7000.JPG"]
    owner_id = theirs["owner_id"]
    assert (theirs["shift_s"], theirs["owner_shift_s"], theirs["partner"]) == (600, None, "Alex")
    camera = next(c for c in found["cameras"] if c["owner_id"] == owner_id)
    assert [(p["shift_s"], p["mine"]) for p in camera["periods"]] == [(600, False)]
    assert camera["differs"] is False
    assert photos(found)["IMG_0050.JPG"]["shift_s"] == -FAST_S

    # The account sees it otherwise: its own wins, marked where it is not the owner's.
    shift(signed_in, None, None, 300, owner_id=owner_id)
    found = day(signed_in)
    theirs = photos(found)["IMG_7000.JPG"]
    assert (theirs["shift_s"], theirs["owner_shift_s"]) == (300, 600)
    camera = next(c for c in found["cameras"] if c["owner_id"] == owner_id)
    assert camera["differs"] is True
    listed = signed_in.get("/api/clocks", params={"owner_id": owner_id}).json()
    assert [(p["shift_s"], p["mine"]) for p in listed] == [(300, True), (600, False)]

    # Back to the owner's.
    reset = signed_in.delete("/api/clocks", params={"camera": CANON_ID, "owner_id": owner_id})
    assert reset.status_code == 204
    assert photos(day(signed_in))["IMG_7000.JPG"]["shift_s"] == 600
    # Only of a partner's photos.
    stranger = signed_in.post(
        "/api/clocks", json={"camera": CANON_ID, "shift_s": 1, "owner_id": str(uuid.uuid4())}
    )
    assert (stranger.status_code, stranger.json()["code"]) == (404, "clock_owner_not_found")


def test_file_key() -> None:
    assert file_key("IMG_0393_.jpg") == file_key("IMG_0393.JPG") == ("img_", 393)
    assert file_key("IMG_0460+.JPG") == ("img_", 460)
    assert file_key("IMG_20181016_155100.jpg") == ("img_20181016_155100", None)
    assert file_key("holiday.jpg") == ("holiday", None)


OWNER = uuid.uuid4()


def _photo(name: str, clock: str, located: bool = False) -> DayPhoto:
    at = datetime.fromisoformat(clock)
    return DayPhoto(
        asset_id=uuid.uuid4(),
        account_id=OWNER,
        camera=CANON_ID,
        file_name=name,
        type="IMAGE",
        clock=at,
        time=at,
        shift_s=0,
        period_id=None,
        owner_shift_s=None,
        latitude=1.0 if located else None,
        longitude=1.0 if located else None,
        place="camera" if located else None,
        place_source=None,
        version=None,
        overlap=False,
    )


def test_copies_not_whole_hours_apart_stay_apart() -> None:
    first = _photo("IMG_0001.JPG", "2024-05-14T10:00:00")
    other = _photo("IMG_0001.JPG", "2024-05-14T11:30:00")

    assert len(merge_copies([first, other])) == 2


def test_the_same_step_again_and_again_is_no_cut() -> None:
    # Copies three hours off mixed in by their numbers, not a clock set back.
    mixed = [
        _photo("IMG_0001.JPG", "2024-05-14T13:00:00"),
        _photo("IMG_0002.JPG", "2024-05-14T10:01:00"),
        _photo("IMG_0003.JPG", "2024-05-14T13:02:00"),
        _photo("IMG_0004.JPG", "2024-05-14T10:03:00"),
    ]

    assert cuts(mixed) == []


def _nearby_in_time(client: TestClient, photo: str) -> dict[str, Any]:
    modules = client.get(f"/api/assets/{photo}/suggestions").json()
    block: dict[str, Any] = next(m for m in modules if m["module"] == "time_neighbors")
    return block


def test_nearby_in_time_takes_the_shifts(signed_in: TestClient, library: Library) -> None:
    photo = library["IMG_0050.JPG"]
    names = {v: k for k, v in library.items()}
    # By the clock: 7 minutes after the phone was at B.
    block = _nearby_in_time(signed_in, photo)
    before = next(p for p in block["track"] if p["role"] == "before")
    assert (names[before["asset_id"]], before["delta_s"]) == ("PHONE_2.HEIC", -420)
    assert block["shift_s"] == 0

    shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)
    block = _nearby_in_time(signed_in, photo)

    assert block["shift_s"] == -FAST_S
    roles = {p["role"]: p for p in block["track"] if p["role"]}
    assert (names[roles["before"]["asset_id"]], roles["before"]["delta_s"]) == (
        "PHONE_1.HEIC",
        -3600,
    )
    assert roles["after"]["delta_s"] == 3600
    canon = next(p for p in block["track"] if names[p["asset_id"]] == "IMG_0100.JPG")
    # The other Canon photo, lined up too: on the time of the day, the shift said.
    assert (canon["local_taken_at"], canon["delta_s"], canon["shift_s"]) == (
        "2024-05-14T11:00:00",
        3600,
        -FAST_S,
    )
    between = next(c for c in block["candidates"] if c["kind"] == "between")
    assert between["latitude"] == pytest.approx(35.005, abs=1e-6)


def test_a_shift_brings_a_photo_into_the_window_and_out_of_it(
    signed_in: TestClient, library: Library
) -> None:
    photo = library["IMG_0010.JPG"]
    # Four days before the phone: nobody near.
    assert _nearby_in_time(signed_in, photo)["track"] == []

    # Its clock was four days and a half slow.
    shift(signed_in, "2024-05-10T00:00:00", "2024-05-11T00:00:00", (4 * 24 - 1) * 3600)
    block = _nearby_in_time(signed_in, photo)
    names = {v: k for k, v in library.items()}
    assert names[block["track"][0]["asset_id"]] == "PHONE_1.HEIC"

    # The other way: a photo of the day goes off it (and off its own camera's photos).
    shift(signed_in, "2024-05-14T11:00:00", "2024-05-14T11:30:00", 2 * 24 * 3600)
    assert _nearby_in_time(signed_in, library["IMG_0050.JPG"])["track"] == []


def test_the_chosen_photos_take_the_shifts(signed_in: TestClient, library: Library) -> None:
    shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)

    response = signed_in.post("/api/selection/suggestions", json={"ids": [library["IMG_0050.JPG"]]})
    block = next(m for m in response.json() if m["module"] == "time_neighbors")

    names = {v: k for k, v in library.items()}
    before = next(p for p in block["track"] if p["role"] == "before")
    assert (names[before["asset_id"]], before["delta_s"]) == ("PHONE_1.HEIC", -3600)


def _nearby_marks(client: TestClient, **params: str) -> dict[str, str | None]:
    items = client.get("/api/assets", params={"month": "2024-05"} | params).json()
    return {item["file_name"]: item["nearby"] for item in items}


def test_the_gallery_mark_nearby_in_time_takes_the_shifts(
    signed_in: TestClient, library: Library
) -> None:
    # Within 15 minutes of the phone at B by the clock (11:07 against 11:00).
    assert _nearby_marks(signed_in)["IMG_0050.JPG"] == "other_camera"

    # On the time of the day it was at 10:00: an hour from anyone.
    shift(signed_in, "2024-05-14T11:00:00", "2024-05-14T11:30:00", -FAST_S)
    assert _nearby_marks(signed_in)["IMG_0050.JPG"] is None
    assert "IMG_0050.JPG" not in _nearby_marks(signed_in, nearby="true")

    # The photo of the 10th, four days slow: by the phone at 9:00.
    shift(signed_in, "2024-05-10T00:00:00", "2024-05-11T00:00:00", (4 * 24 - 3) * 3600 - 300)
    assert _nearby_marks(signed_in)["IMG_0010.JPG"] == "other_camera"
    assert "IMG_0010.JPG" in _nearby_marks(signed_in, nearby="true")


def test_the_gallery_mark_takes_the_moments(signed_in: TestClient, fake_immich: FakeImmich) -> None:
    def zoned(name: str, utc: str, local: str, zone: str, place: bool = False) -> None:
        fake_immich.add_asset(
            taken=f"2024-05-14T{utc}",
            localDateTime=f"2024-05-14T{local}Z",
            originalFileName=name,
            exif=PHONE | {"timeZone": zone} | (A if place else {}),
        )

    zoned("PHONE_1.HEIC", "08:00:00", "09:00:00", "UTC+1", place=True)
    # Flown east: ten minutes on, though its clock went on by two hours and ten.
    zoned("PHONE_2.HEIC", "08:10:00", "11:10:00", "UTC+3")
    # Flown west: five minutes on by the clock, three hours by the moment.
    zoned("PHONE_3.HEIC", "11:05:00", "09:05:00", "UTC-2")
    # No zone of its own: by the clock, five minutes on.
    fake_immich.add_asset(taken="2024-05-14T09:05:00", originalFileName="IMG_0001.JPG", exif=CANON)
    sync(signed_in)

    marks = _nearby_marks(signed_in)
    assert (marks["PHONE_2.HEIC"], marks["PHONE_3.HEIC"]) == ("same_camera", None)
    assert marks["IMG_0001.JPG"] == "other_camera"


def test_the_gallery_mark_takes_the_drift(signed_in: TestClient, library: Library) -> None:
    assert _nearby_marks(signed_in)["IMG_0201.JPG"] is None

    # Right on the 4th, six minutes a day slower since: on the 14th at 14:10 by its clock, an
    # hour and 4 minutes off, by the phone at 13:00.
    shift(signed_in, "2024-05-04T00:00:00", None, 0, drift_s_per_day=-360)

    assert _nearby_marks(signed_in)["IMG_0201.JPG"] == "other_camera"
    assert photos(day(signed_in))["IMG_0201.JPG"]["time"].startswith("2024-05-14T13:06:2")


def test_the_gallery_mark_takes_a_shifted_neighbor(
    signed_in: TestClient, fake_immich: FakeImmich, library: Library
) -> None:
    fake_immich.add_asset(taken="2024-05-14T12:30:00", originalFileName="PHONE_4.HEIC", exif=PHONE)
    sync(signed_in, full=True)
    # The Canon at B is 23 minutes before it by the clock.
    assert _nearby_marks(signed_in)["PHONE_4.HEIC"] is None

    # Its clock was half an hour slow: at B at 12:37.
    shift(signed_in, "2024-05-14T12:00:00", "2024-05-14T12:30:00", 30 * 60)

    assert _nearby_marks(signed_in)["PHONE_4.HEIC"] == "other_camera"


def test_the_day_opens_on_the_latest_without_a_location(
    signed_in: TestClient, library: Library
) -> None:
    assert signed_in.get("/api/day").json() == {"day": "2024-05-15"}

    found = day(signed_in)
    tile = photos(found)["IMG_0050.JPG"]["item"]
    assert (tile["id"], tile["has_location"], tile["nearby"]) == (
        library["IMG_0050.JPG"],
        False,
        "other_camera",
    )
    # No photo with a zone in the fake library.
    assert found["utc_offset_s"] is None


def test_the_offset_from_utc_of_the_day(signed_in: TestClient, fake_immich: FakeImmich) -> None:
    # Immich has the moment in UTC and the time of the place.
    fake_immich.add_asset(
        taken="2024-05-14T08:00:00",
        localDateTime="2024-05-14T10:00:00Z",
        originalFileName="zoned.heic",
        exif=PHONE | {"timeZone": "UTC+2"},
    )
    sync(signed_in)

    assert day(signed_in)["utc_offset_s"] == 7200


def test_a_phone_that_changed_its_zone_lies_by_the_moment(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    def zoned(name: str, utc: str, local: str, zone: str) -> None:
        fake_immich.add_asset(
            taken=f"2024-05-14T{utc}",
            localDateTime=f"2024-05-14T{local}Z",
            originalFileName=name,
            exif=PHONE | {"timeZone": zone} | A,
        )

    # Flown east between them: two hours apart, though its clock went on by four.
    zoned("PHONE_1.HEIC", "08:00:00", "09:00:00", "UTC+1")
    zoned("PHONE_2.HEIC", "10:00:00", "13:00:00", "UTC+3")
    zoned("PHONE_3.HEIC", "11:00:00", "14:00:00", "UTC+3")
    fake_immich.add_asset(taken="2024-05-14T12:30:00", originalFileName="IMG_0001.JPG", exif=CANON)
    sync(signed_in)

    found = day(signed_in)
    times = {p["file_name"]: p["time"][11:16] for p in found["photos"]}
    # On the time of the day: that of most of its photos, UTC+3.
    assert times == {
        "PHONE_1.HEIC": "11:00",
        "IMG_0001.JPG": "12:30",
        "PHONE_2.HEIC": "13:00",
        "PHONE_3.HEIC": "14:00",
    }
    assert found["photos"][0]["file_name"] == "PHONE_1.HEIC"
    assert found["utc_offset_s"] == 3 * 3600
    timed = {c["label"]: c["timed"] for c in found["cameras"]}
    assert timed == {"Apple iPhone 15 Pro Max": True, "Canon EOS 600D": False}
    # The calendar counts them on the same day.
    days = signed_in.get("/api/day/month/2024-05").json()["days"]
    assert [(d["day"], d["photos"]) for d in days] == [("2024-05-14", 4)]


def test_a_shift_is_tried_before_it_is_set(signed_in: TestClient, library: Library) -> None:
    owner = day(signed_in)["cameras"][0]["owner_id"]
    go_along(signed_in)
    tried = f"{owner}|{-FAST_S}|{CANON_ID}"

    found = signed_in.get("/api/day/2024-05-14", params={"trying": tried}).json()

    shown = photos(found)["IMG_0050.JPG"]
    assert (shown["time"], shown["shift_s"]) == ("2024-05-14T10:00:00", -FAST_S)
    assert suggestion(found, library["IMG_0050.JPG"])["before"] == library["PHONE_1.HEIC"]
    # Nothing set.
    assert signed_in.get("/api/clocks").json() == []
    assert photos(day(signed_in))["IMG_0050.JPG"]["shift_s"] == 0
    # It wins over a period set.
    shift(signed_in, None, None, 600)
    found = signed_in.get("/api/day/2024-05-14", params={"trying": tried}).json()
    assert photos(found)["IMG_0050.JPG"]["shift_s"] == -FAST_S
    bad = signed_in.get("/api/day/2024-05-14", params={"trying": "x|1|y"})
    assert (bad.status_code, bad.json()["code"]) == (422, "clock_trying_invalid")


def test_a_shift_is_tried_from_a_photo_on(signed_in: TestClient, library: Library) -> None:
    owner = day(signed_in)["cameras"][0]["owner_id"]
    tried = f"{owner}|-3600|{CANON_ID}"

    found = signed_in.get(
        "/api/day/2024-05-14", params={"trying": tried, "trying_from": "2024-05-14T12:07:00"}
    ).json()

    shown = photos(found)
    # Before the photo: as they were; from it on: moved.
    assert shown["IMG_0050.JPG"]["shift_s"] == 0
    assert shown["IMG_0100.JPG"]["shift_s"] == -3600
    assert shown["IMG_0200.JPG"]["time"] == "2024-05-14T14:00:00"
    assert signed_in.get("/api/clocks").json() == []


def test_a_camera_is_hidden_on_the_day(signed_in: TestClient, library: Library) -> None:
    cameras = day(signed_in)["cameras"]
    phone = next(c for c in cameras if c["camera"] != CANON_ID)
    hide = f"{phone['owner_id']}|{phone['camera']}"

    found = signed_in.get("/api/day/2024-05-14", params={"hide": hide}).json()

    # Still listed, its photos out of the day: no way, nothing offered by them.
    assert {c["camera"]: c["hidden"] for c in found["cameras"]} == {
        CANON_ID: False,
        phone["camera"]: True,
    }
    assert all(p["camera"] != phone["camera"] for p in found["photos"])
    offered = [s for s in found["suggestions"] if s["asset_id"] == library["IMG_0050.JPG"]]
    assert all(library["PHONE_1.HEIC"] not in (s["before"], s["after"]) for s in offered)
    bad = signed_in.get("/api/day/2024-05-14", params={"hide": "x|y"})
    assert (bad.status_code, bad.json()["code"]) == (422, "day_hide_invalid")


def test_the_journey_of_a_camera(
    signed_in: TestClient, fake_immich: FakeImmich, library: Library
) -> None:
    # The Canon took photos on the 10th, the 14th and the 15th; and the 17th, two days on.
    fake_immich.add_asset(taken="2024-05-17T09:00:00", originalFileName="IMG_0400.JPG", exif=CANON)
    sync(signed_in, full=True)

    trip = signed_in.get("/api/day/2024-05-14/trip", params={"camera": CANON_ID}).json()

    # Three days without one before the 14th: the 10th is another journey.
    assert trip == {"valid_from": "2024-05-14T00:00:00", "valid_to": "2024-05-18T00:00:00"}


def test_the_calendar_of_a_month(signed_in: TestClient, library: Library) -> None:
    found = signed_in.get("/api/day/month/2024-05").json()["days"]

    # By the clocks: the 10th, the 13th (the evening), the 14th, the 15th (after midnight).
    assert [(d["day"], d["photos"], d["unlocated"]) for d in found] == [
        ("2024-05-10", 1, 1),
        ("2024-05-13", 2, 0),
        ("2024-05-14", 8, 4),
        ("2024-05-15", 1, 1),
    ]
    assert signed_in.get("/api/day/month/2024-06").json() == {"days": []}


def test_the_calendar_counts_as_the_day_lays_the_photos(
    signed_in: TestClient, library: Library
) -> None:
    def counted(**params: str) -> dict[str, tuple[int, int]]:
        found = signed_in.get("/api/day/month/2024-05", params=params).json()["days"]
        return {d["day"]: (d["photos"], d["unlocated"]) for d in found}

    # Two hours slow after midnight: the photo of 01:30 by its clock is of the 14th.
    shift(signed_in, "2024-05-15T00:00:00", "2024-05-16T00:00:00", -7200)
    assert "2024-05-15" not in counted()
    assert counted()["2024-05-14"] == (9, 5)
    # A date right to no day: on none.
    assert signed_in.put(
        f"/api/assets/{library['IMG_0010.JPG']}/date-mark", json={"mark": "month"}
    ).is_success
    assert "2024-05-10" not in counted()
    # A camera left out: not counted.
    phone = next(c for c in day(signed_in)["cameras"] if c["camera"] != CANON_ID)
    hidden = counted(hide=f"{phone['owner_id']}|{phone['camera']}")
    assert hidden["2024-05-14"] == (6, 5)
    assert "2024-05-13" not in hidden
    assert signed_in.get("/api/day/month/2024-13").status_code == 422
    assert signed_in.get("/api/day/month/may").status_code == 422


def test_the_days_next_to_one_as_the_day_lays_the_photos(
    signed_in: TestClient, fake_immich: FakeImmich, library: Library
) -> None:
    def near(**params: str) -> tuple[str | None, ...]:
        found = signed_in.get("/api/day/2024-05-14", params=params).json()
        keys = ("first", "previous_unlocated", "previous", "next", "next_unlocated", "last")
        return tuple(found[key] for key in keys)

    assert near() == (
        "2024-05-10",
        "2024-05-10",
        "2024-05-13",
        "2024-05-15",
        "2024-05-15",
        "2024-05-15",
    )
    # A clock reset to the year 2000, set right by a shift of years: on the 16th, not in 2000.
    fake_immich.add_asset(taken="2000-01-01T12:00:00", originalFileName="IMG_0500.JPG", exif=CANON)
    sync(signed_in, full=True)
    assert near()[0] == "2000-01-01"
    years = datetime(2024, 5, 16, 12) - datetime(2000, 1, 1, 12)
    shift(signed_in, "2000-01-01T00:00:00", "2000-01-02T00:00:00", int(years.total_seconds()))
    assert near() == (
        "2024-05-10",
        "2024-05-10",
        "2024-05-13",
        "2024-05-15",
        "2024-05-15",
        "2024-05-16",
    )
    # Two hours slow after midnight: the photo of 01:30 by its clock is of the 14th.
    shift(signed_in, "2024-05-15T00:00:00", "2024-05-16T00:00:00", -7200)
    assert near()[3:] == ("2024-05-16", "2024-05-16", "2024-05-16")
    # A date right to no day: on none.
    assert signed_in.put(
        f"/api/assets/{library['IMG_0010.JPG']}/date-mark", json={"mark": "month"}
    ).is_success
    assert near()[:3] == ("2024-05-13", None, "2024-05-13")
    # A camera left out: its days are no days next to one.
    phone = next(c for c in day(signed_in)["cameras"] if c["camera"] != CANON_ID)
    assert near(hide=f"{phone['owner_id']}|{phone['camera']}")[:3] == ("2024-05-14", None, None)


def test_a_photo_set_on_the_way_is_offered_again_once_the_clock_changes(
    signed_in: TestClient, library: Library
) -> None:
    photo = library["IMG_0050.JPG"]
    go_along(signed_in)
    # By its clock, 7 minutes after the phone at B: set there on the way.
    offered = suggestion(day(signed_in), photo)
    point = {"latitude": offered["latitude"], "longitude": offered["longitude"]}
    assert signed_in.put(
        f"/api/assets/{photo}/location", json=point | {"via": "day_way"}
    ).is_success
    found = day(signed_in)
    assert found["moved"] == []
    assert photos(found)["IMG_0050.JPG"]["place_source"] == "day_way"

    # The Canon 67 minutes fast, tried: at 10:00, half way from A to B, some 550 m off.
    owner = found["cameras"][0]["owner_id"]
    tried = signed_in.get(
        "/api/day/2024-05-14", params={"trying": f"{owner}|{-FAST_S}|{CANON_ID}"}
    ).json()
    [moved] = tried["moved"]
    assert moved["asset_id"] == photo
    assert moved["latitude"] == pytest.approx(35.005, abs=1e-6)
    assert 400 < moved["distance_m"] < 700
    # Set: the same, without trying.
    shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)
    assert [m["asset_id"] for m in day(signed_in)["moved"]] == [photo]

    # Set again on the way: nothing to offer. A place set by hand is never offered.
    again = {"latitude": moved["latitude"], "longitude": moved["longitude"]}
    assert signed_in.put(
        f"/api/assets/{photo}/location", json=again | {"via": "day_way"}
    ).is_success
    assert day(signed_in)["moved"] == []
    assert signed_in.put(f"/api/assets/{photo}/location", json=point).is_success
    assert day(signed_in)["moved"] == []


def test_a_photo_follows_the_way_of_its_own_camera_unless_it_went_along_another(
    signed_in: TestClient, library: Library
) -> None:
    # D-336: the phone was at B at 11:00, the Canon's own photo with a location at 12:07.
    photo = library["IMG_0050.JPG"]
    found = day(signed_in)
    alone = suggestion(found, photo)
    assert alone["after"] == library["IMG_0100.JPG"]
    assert alone["before"] is None
    ways = {w["camera"]: w for w in found["ways"]}
    assert set(ways) == {PHONE_ID, CANON_ID}
    assert ways[PHONE_ID]["cameras"] == []

    go_along(signed_in)
    found = day(signed_in)
    assert suggestion(found, photo)["before"] == library["PHONE_2.HEIC"]
    assert {w["camera"]: w["cameras"] for w in found["ways"]}[PHONE_ID] == [CANON_ID]

    go_along(signed_in, on=False)
    assert suggestion(day(signed_in), photo)["after"] == library["IMG_0100.JPG"]


def test_a_camera_without_a_way_of_its_own_gets_no_point(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.add_asset(taken="2024-05-14T09:00:00", originalFileName="P1.HEIC", exif=PHONE | A)
    fake_immich.add_asset(taken="2024-05-14T11:00:00", originalFileName="P2.HEIC", exif=PHONE | B)
    fake_immich.add_asset(taken="2024-05-14T10:00:00", originalFileName="IMG_1.JPG", exif=CANON)
    sync(signed_in)

    found = day(signed_in)
    assert found["suggestions"] == []
    assert [w["camera"] for w in found["ways"]] == [PHONE_ID]

    go_along(signed_in)
    assert len(day(signed_in)["suggestions"]) == 1


def test_a_camera_does_not_go_along_its_own_way(signed_in: TestClient, library: Library) -> None:
    owner = day(signed_in)["cameras"][0]["owner_id"]
    response = signed_in.put(
        "/api/day/2024-05-14/ways",
        json={"owner_id": owner, "way_camera": CANON_ID, "camera": CANON_ID, "on": True},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "day_way_own"


def test_a_camera_whose_photos_lie_on_a_way_seems_to_have_gone_along(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    for name, at, place in (
        ("P1.HEIC", "09:00", A),
        ("P2.HEIC", "11:00", C),
    ):
        fake_immich.add_asset(
            taken=f"2024-05-14T{at}:00", originalFileName=name, exif=PHONE | place
        )
    # Half way from A to C at 10:00, and at B again a minute later: on the way of the phone.
    for name, at in (("IMG_1.JPG", "10:00"), ("IMG_2.JPG", "10:01")):
        fake_immich.add_asset(taken=f"2024-05-14T{at}:00", originalFileName=name, exif=CANON | B)
    sync(signed_in)

    ways = {w["camera"]: w for w in day(signed_in)["ways"]}

    assert ways[PHONE_ID]["likely"] == [CANON_ID]
    assert ways[CANON_ID]["likely"] == []
    go_along(signed_in)
    ways = {w["camera"]: w for w in day(signed_in)["ways"]}
    assert ways[PHONE_ID]["likely"] == []


def test_a_camera_may_go_along_the_way_of_a_partners_camera(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,
    partner: UUID,  # noqa: F811
) -> None:
    theirs = _partner_canon(signed_in, fake_immich, partner, "IMG_7000.JPG", "2024-05-14T11:05:00")
    partners_list(signed_in)
    photo = library["IMG_0050.JPG"]
    assert suggestion(day(signed_in), photo)["before"] is None
    owner_id = photos(day(signed_in))["IMG_7000.JPG"]["owner_id"]
    assert any(w["owner_id"] == owner_id for w in day(signed_in)["ways"])

    go_along(signed_in, way=CANON_ID, owner=owner_id)

    assert suggestion(day(signed_in), photo)["before"] == theirs
    # Only the way of a partner.
    stranger = signed_in.put(
        "/api/day/2024-05-14/ways",
        json={
            "owner_id": str(uuid.uuid4()),
            "way_camera": CANON_ID,
            "camera": CANON_ID,
            "on": True,
        },
    )
    assert stranger.status_code == 404


def group(client: TestClient, action: str, *members: dict[str, Any], expect: int = 204) -> None:
    response = client.put("/api/day/2024-05-14/groups", json={"action": action, "members": members})
    assert response.status_code == expect, response.text


def camera(client: TestClient, which: str, owner: str | None = None) -> dict[str, Any]:
    return {"owner_id": owner or day(client)["cameras"][0]["owner_id"], "camera": which}


def test_cameras_together_go_along_the_ways_of_each_other(
    signed_in: TestClient, library: Library
) -> None:
    # D-337: a group is both ways; the links of D-336 are what it is made of.
    phone, canon = camera(signed_in, PHONE_ID), camera(signed_in, CANON_ID)
    group(signed_in, "join", phone, canon)
    found = day(signed_in)
    assert found["groups"] == [[phone | {"device_id": None}, canon | {"device_id": None}]]
    ways = {w["camera"]: w["cameras"] for w in found["ways"]}
    assert ways == {PHONE_ID: [CANON_ID], CANON_ID: [PHONE_ID]}
    assert suggestion(found, library["IMG_0050.JPG"])["before"] == library["PHONE_2.HEIC"]

    # Joined again with one of them: the same group, nothing twice.
    group(signed_in, "join", canon, phone)
    assert len(day(signed_in)["groups"]) == 1

    group(signed_in, "leave", canon)
    found = day(signed_in)
    assert found["groups"] == []
    assert {w["camera"]: w["cameras"] for w in found["ways"]} == {PHONE_ID: [], CANON_ID: []}
    assert suggestion(found, library["IMG_0050.JPG"])["after"] == library["IMG_0100.JPG"]


def test_a_photo_set_while_together_stays_when_they_part(
    signed_in: TestClient, library: Library
) -> None:
    # Part of the day together, part apart: each step of setting holds (D-337).
    photo = library["IMG_0050.JPG"]
    phone, canon = camera(signed_in, PHONE_ID), camera(signed_in, CANON_ID)
    group(signed_in, "join", phone, canon)
    offered = suggestion(day(signed_in), photo)
    point = {"latitude": offered["latitude"], "longitude": offered["longitude"]}
    assert signed_in.put(
        f"/api/assets/{photo}/location", json=point | {"via": "day_way"}
    ).is_success

    group(signed_in, "leave", phone, canon)
    # Apart, the photo is not offered anew: its clock is as it was when it was set.
    found = day(signed_in)
    assert found["moved"] == []
    assert photos(found)["IMG_0050.JPG"]["place_source"] == "day_way"
    # The others of the Canon go on its own way.
    other = suggestion(found, library["IMG_0201.JPG"])
    assert other["after"] == library["IMG_0100.JPG"] or other["before"] == library["IMG_0100.JPG"]

    # A clock changed: offered again where the ways of the day put it now, half way from A to B
    # on the way of the phone once the two are together again.
    shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)
    group(signed_in, "join", phone, canon)
    [moved] = day(signed_in)["moved"]
    assert moved["asset_id"] == photo
    assert moved["latitude"] == pytest.approx(35.005, abs=1e-6)


def test_a_group_has_a_camera_of_the_account(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,
    partner: UUID,  # noqa: F811
) -> None:
    _partner_canon(signed_in, fake_immich, partner, "IMG_7000.JPG", "2024-05-14T11:05:00")
    partners_list(signed_in)
    owner_id = photos(day(signed_in))["IMG_7000.JPG"]["owner_id"]
    theirs = camera(signed_in, CANON_ID, owner=owner_id)
    group(signed_in, "join", theirs, expect=422)
    group(signed_in, "join", camera(signed_in, CANON_ID), expect=422)
    stranger = camera(signed_in, CANON_ID, owner=str(uuid.uuid4()))
    group(signed_in, "join", stranger, camera(signed_in, CANON_ID), expect=404)
    group(signed_in, "join", {"camera": CANON_ID, "device_id": str(uuid.uuid4())}, expect=422)

    # With a partner's camera: the Canon goes along its way; theirs is not the account's to move.
    group(signed_in, "join", theirs, camera(signed_in, CANON_ID))
    found = day(signed_in)
    assert [len(g) for g in found["groups"]] == [2]
    assert suggestion(found, library["IMG_0050.JPG"])["before"] is not None
    group(signed_in, "leave", theirs)
    assert day(signed_in)["groups"] == []


def test_a_camera_that_seems_to_have_been_together_is_offered(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    for name, at, place in (("P1.HEIC", "09:00", A), ("P2.HEIC", "11:00", C)):
        fake_immich.add_asset(
            taken=f"2024-05-14T{at}:00", originalFileName=name, exif=PHONE | place
        )
    for name, at in (("IMG_1.JPG", "10:00"), ("IMG_2.JPG", "10:01")):
        fake_immich.add_asset(taken=f"2024-05-14T{at}:00", originalFileName=name, exif=CANON | B)
    sync(signed_in)

    found = day(signed_in)
    owner = found["cameras"][0]["owner_id"]
    assert found["together"] == [
        {"camera": CANON_ID, "other": {"owner_id": owner, "camera": PHONE_ID, "device_id": None}}
    ]
    group(signed_in, "join", camera(signed_in, PHONE_ID), camera(signed_in, CANON_ID))
    assert day(signed_in)["together"] == []
