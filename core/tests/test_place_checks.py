# SPDX-License-Identifier: AGPL-3.0-or-later
"""Places to check: a camera that seems to have jumped (D-361)."""

import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from conftest import FakeImmich, sync
from fastapi.testclient import TestClient

from steward.immich import ImmichClient, ImmichError
from steward.place_checks import Case, Shot, find

# Two places 1300 km apart, two in one town, and a point beside the first.
HERE = (38.7223, -9.1393)
FAR = (43.2965, 5.3698)
STREET = (38.7280, -9.1393)
BESIDE = (38.7224, -9.1394)
START = datetime(2024, 5, 1, 10)


def shots(*steps: tuple[float, tuple[float, float]]) -> list[Shot]:
    """(minutes from the start, place)."""
    return [Shot(uuid.uuid4(), START + timedelta(minutes=at), *place) for at, place in steps]


def cases(*steps: tuple[float, tuple[float, float]], repeats: int = 3) -> list[Case]:
    return find("camera", shots(*steps), repeats)


def test_a_jump_there_and_back() -> None:
    row = shots((0, HERE), (1, HERE), (2, FAR), (3, FAR), (4, BESIDE))
    # In any order.
    (case,) = find("camera", row[::-1], 10)
    assert (case.switches, case.fast) == (2, True)
    assert case.sides == [0, 0, 1, 1, 0]
    assert case.id == row[2].id
    assert case.ends == {s.id for s in row[1:]}
    assert case.point(1) == FAR
    assert 1_250_000 < case.distance_m < 1_350_000


def test_one_fast_move_is_enough() -> None:
    """A wrong place set to photos hours before the next ones."""
    (case,) = cases((0, HERE), (1, FAR), (60 * 20, HERE))
    assert case.fast


def test_a_journey_is_no_case() -> None:
    assert not cases((0, HERE), (60 * 10, FAR), (60 * 20, HERE))
    # Fast, but not back; and back only after two days.
    assert not cases((0, HERE), (1, FAR), (2, FAR))
    assert not cases((0, HERE), (1, FAR), (60 * 48, HERE))


def test_moving_around_the_other_place_is_no_jump() -> None:
    on_the_way = (41.0, -2.0)
    assert not cases((0, HERE), (1, FAR), (2, on_the_way), (3, HERE))


def test_over_and_over_between_two_places() -> None:
    walk = [(n * 30.0, HERE if n % 2 == 0 else STREET) for n in range(5)]
    (case,) = cases(*walk)
    assert (case.switches, case.fast, case.sides) == (4, False, [0, 1, 0, 1, 0])
    assert not cases(*walk, repeats=5)
    # There and back once, only when asked for.
    assert not cases(*walk[:3])
    assert len(cases(*walk[:3], repeats=2)) == 1


def test_a_slow_move_does_not_hide_the_jump_after_it() -> None:
    (case,) = cases((0, STREET), (60, HERE), (61, FAR), (62, HERE))
    assert case.switches == 2
    assert case.point(1) == FAR


def test_photos_at_a_made_up_time_are_left_out() -> None:
    same = [(0.0, HERE if n % 2 else FAR) for n in range(8)]
    assert not cases(*same)


def test_photos_around_a_case_are_shown_with_it() -> None:
    before = [(float(n), HERE) for n in range(30)]
    (case,) = cases(*before, (30, FAR), (31, HERE), (32, HERE), (33, STREET))
    # Ten before the move, and after it those still there: a street away is the same place
    # beside a jump this far.
    assert case.sides == [0] * 11 + [1] + [0] * 3


# --- Over the API ---------------------------------------------------------------------------------

Photos = dict[str, tuple[str, str]]


def at(place: tuple[float, float]) -> dict[str, float]:
    return {"latitude": place[0], "longitude": place[1]}


@pytest.fixture
def photos(signed_in: TestClient, fake_immich: FakeImmich) -> Photos:
    """Name -> (local id, Immich id): a camera at one place, two photos far away among them."""
    places = {"a": HERE, "b": BESIDE, "x": FAR, "y": FAR, "c": HERE}
    immich_ids = {
        name: fake_immich.add_asset(
            taken=f"2024-05-01T10:0{n}:00", exif=at(place), originalFileName=f"{name}.jpg"
        )
        for n, (name, place) in enumerate(places.items())
    }
    sync(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    by_name = {item["file_name"]: item["id"] for item in items}
    return {name: (by_name[f"{name}.jpg"], i) for name, i in immich_ids.items()}


def listed(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/checks/places")
    assert response.status_code == 200, response.text
    found: list[dict[str, Any]] = response.json()
    return found


def point(fake: FakeImmich, photo: tuple[str, str]) -> tuple[float, float]:
    exif = fake.assets[photo[1]]["exifInfo"]
    return exif["latitude"], exif["longitude"]


def test_a_case_and_its_photos(signed_in: TestClient, photos: Photos) -> None:
    (case,) = listed(signed_in)
    assert (case["id"], case["switches"], case["fast"]) == (photos["x"][0], 2, True)
    assert case["camera"] == "Canon EOS 300D"
    assert (case["ok"], case["lasted_s"]) == (False, 180)
    assert [s["photos"] for s in case["sides"]] == [3, 2]
    detail = signed_in.get(f"/api/checks/places/{case['id']}").json()
    assert [p["item"]["id"] for p in detail["photos"]] == [photos[n][0] for n in "abxyc"]
    assert [p["side"] for p in detail["photos"]] == [0, 0, 1, 1, 0]
    missing = signed_in.get(f"/api/checks/places/{photos['a'][0]}")
    assert (missing.status_code, missing.json()["code"]) == (404, "check_not_found")


def test_all_is_right_until_a_photo_moves(signed_in: TestClient, photos: Photos) -> None:
    ids = [p[0] for p in photos.values()]
    for _ in range(2):
        body = {"ids": ids, "ok": True}
        assert signed_in.put("/api/checks/places/ok", json=body).status_code == 204
    assert [c["ok"] for c in listed(signed_in)] == [True]

    elsewhere = at((48.8566, 2.3522))
    for name in "xy":
        signed_in.put(f"/api/assets/{photos[name][0]}/location", json=elsewhere)
    assert [c["ok"] for c in listed(signed_in)] == [False]

    signed_in.put("/api/checks/places/ok", json={"ids": ids, "ok": True})
    assert [c["ok"] for c in listed(signed_in)] == [True]
    signed_in.put("/api/checks/places/ok", json={"ids": ids, "ok": False})
    assert [c["ok"] for c in listed(signed_in)] == [False]


def test_to_the_other_place_and_back(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    body = {
        "ids": [photos[n][0] for n in "xy"],
        "to": [photos[n][0] for n in "abc"],
    }
    moved = signed_in.post("/api/checks/places/move", json=body)
    assert moved.status_code == 200, moved.text
    assert moved.json()["written"] == 2
    # Each at the point of the nearest in time.
    assert point(fake_immich, photos["x"]) == BESIDE
    assert point(fake_immich, photos["y"]) == HERE
    assert listed(signed_in) == []

    undone = signed_in.post(
        "/api/selection/location/undo", json={"batch_id": moved.json()["batch_id"]}
    )
    assert undone.json() == {"undone": 2, "changed": 0, "failed": 0}
    assert point(fake_immich, photos["x"]) == point(fake_immich, photos["y"]) == FAR
    assert len(listed(signed_in)) == 1


def test_a_failure_on_the_way_keeps_what_was_written(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    photos: Photos,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write = ImmichClient.set_locations
    calls = 0

    async def once(self: Any, *args: Any) -> None:
        nonlocal calls
        calls += 1
        if calls > 1:
            raise ImmichError("gone")
        await write(self, *args)

    monkeypatch.setattr(ImmichClient, "set_locations", once)
    body = {"ids": [photos[n][0] for n in "xy"], "to": [photos[n][0] for n in "abc"]}
    assert signed_in.post("/api/checks/places/move", json=body).status_code == 502
    assert point(fake_immich, photos["x"]) == BESIDE
    assert point(fake_immich, photos["y"]) == FAR
    assert signed_in.get(f"/api/assets/{photos['x'][0]}").json()["can_undo"] is True


def test_the_same_photo_cannot_be_both(signed_in: TestClient, photos: Photos) -> None:
    body = {"ids": [photos["x"][0]], "to": [photos["x"][0]]}
    response = signed_in.post("/api/checks/places/move", json=body)
    assert (response.status_code, response.json()["code"]) == (422, "check_same_photos")


def test_rough_places_and_dates_are_not_asked_about(signed_in: TestClient, photos: Photos) -> None:
    ids = [photos[n][0] for n in "xy"]
    signed_in.put("/api/selection/place-mark", json={"ids": ids, "mark": "city"})
    assert listed(signed_in) == []
    signed_in.put("/api/selection/place-mark", json={"ids": ids, "mark": None})
    assert len(listed(signed_in)) == 1
    signed_in.put("/api/selection/date-mark", json={"ids": ids, "mark": "wrong"})
    assert listed(signed_in) == []


def test_the_number_of_repeats_is_a_setting(signed_in: TestClient, fake_immich: FakeImmich) -> None:
    for n in range(4):
        fake_immich.add_asset(
            taken=f"2024-05-01T1{n}:00:00", exif=at(HERE if n % 2 == 0 else STREET)
        )
    sync(signed_in)
    assert signed_in.get("/api/settings").json()["check_repeats"] == 3
    (case,) = listed(signed_in)
    assert (case["switches"], case["fast"]) == (3, False)
    signed_in.put("/api/settings", json={"check_repeats": 4})
    assert listed(signed_in) == []
    assert signed_in.put("/api/settings", json={"check_repeats": 1}).status_code == 422
