# SPDX-License-Identifier: AGPL-3.0-or-later
"""Locations cleared on the Day, and put back (D-356)."""

import uuid
from typing import Any

import pytest
from conftest import FakeImmich, sync
from fastapi.testclient import TestClient

from steward import locations

CAMERA = {"latitude": -33.8568, "longitude": 151.2153}
IN_IMMICH = {"latitude": 64.1466, "longitude": -21.9426}
OURS = {"latitude": 35.0116, "longitude": 135.7681}
OURS_2 = {"latitude": 35.0394, "longitude": 135.7292}
TAG = "steward/estimated"
DAY = "2024-05-01"
NOWHERE = (None, None)

Photos = dict[str, tuple[str, str]]


@pytest.fixture(autouse=True)
def fast_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(locations, "CLEAR_POLL_S", 0.0)


@pytest.fixture
def photos(signed_in: TestClient, fake_immich: FakeImmich) -> Photos:
    """Name -> (local id, Immich id)."""
    immich_ids = {
        "bare": fake_immich.add_asset(taken="2024-05-01T08:00:00"),
        "camera": fake_immich.add_asset(taken="2024-05-01T09:00:00", exif=CAMERA),
        "in_immich": fake_immich.add_asset(taken="2024-05-01T10:00:00", exif=IN_IMMICH),
        "bare_2": fake_immich.add_asset(taken="2024-05-01T11:00:00"),
    }
    fake_immich.file_locations[immich_ids["camera"]] = CAMERA
    sync(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    by_name = {item["file_name"]: item["id"] for item in items}
    return {
        name: (by_name[fake_immich.assets[i]["originalFileName"]], i)
        for name, i in immich_ids.items()
    }


def place(client: TestClient, photo: tuple[str, str], at: dict[str, float], **more: Any) -> None:
    response = client.put(f"/api/assets/{photo[0]}/location", json=at | more)
    assert response.status_code == 200, response.text


def clear(client: TestClient, photos: Photos, what: str, *names: str) -> dict[str, Any]:
    ids = [photos[n][0] for n in names or photos]
    response = client.post(
        "/api/selection/location/clear", json={"ids": ids, "what": what, "day": DAY}
    )
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


def undo(client: TestClient, batch_id: str) -> Any:
    return client.post("/api/selection/location/clear/undo", json={"batch_id": batch_id})


def latest(client: TestClient) -> Any:
    return client.get("/api/selection/location/clear/latest", params={"day": DAY}).json()


def counts(result: dict[str, Any]) -> tuple[int, int, int, int]:
    return result["emptied"], result["restored"], result["kept"], result["failed"]


def at(fake_immich: FakeImmich, photo: tuple[str, str]) -> tuple[float | None, float | None]:
    exif = fake_immich.assets[photo[1]]["exifInfo"]
    return exif["latitude"], exif["longitude"]


def of(point: dict[str, float]) -> tuple[float, float]:
    return point["latitude"], point["longitude"]


def day_places(client: TestClient) -> dict[str, str | None]:
    return {p["asset_id"]: p["place"] for p in client.get(f"/api/day/{DAY}").json()["photos"]}


def test_only_those_set_in_steward(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    place(signed_in, photos["bare"], OURS)
    place(signed_in, photos["bare"], OURS_2)
    place(signed_in, photos["camera"], OURS)
    ids = [p[0] for p in photos.values()]
    preview = signed_in.post("/api/selection/location/clear/preview", json={"ids": ids}).json()
    assert preview == {"located": 3, "steward": 2}
    # A whole day is more than can be chosen by hand.
    many = [*ids, *(str(uuid.uuid4()) for _ in range(2500))]
    whole = signed_in.post("/api/selection/location/clear/preview", json={"ids": many})
    assert whole.json() == preview

    result = clear(signed_in, photos, "steward")
    assert counts(result) == (1, 1, 1, 0)
    assert at(fake_immich, photos["bare"]) == NOWHERE
    assert at(fake_immich, photos["camera"]) == of(CAMERA)
    assert at(fake_immich, photos["in_immich"]) == of(IN_IMMICH)
    assert fake_immich.tag_values(photos["bare"][1]) == set()
    places = day_places(signed_in)
    assert places[photos["bare"][0]] is None
    # Back at the place of the camera, no longer Steward's.
    assert places[photos["camera"][0]] == "camera"
    detail = signed_in.get(f"/api/assets/{photos['bare'][0]}").json()
    assert [c["status"] for c in detail["location_history"]] == ["cleared", "cleared"]
    assert detail["can_undo"] is False


def test_all_but_those_of_the_camera(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    place(signed_in, photos["bare"], OURS)
    result = clear(signed_in, photos, "not_camera")
    assert counts(result) == (2, 0, 1, 0)
    assert at(fake_immich, photos["bare"]) == NOWHERE
    assert at(fake_immich, photos["in_immich"]) == NOWHERE
    assert at(fake_immich, photos["camera"]) == of(CAMERA)
    # Those kept are not part of what an undo puts back.
    assert latest(signed_in)["photos"] == 2


def test_not_camera_gives_the_place_of_the_camera_back(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    place(signed_in, photos["camera"], OURS)
    result = clear(signed_in, photos, "not_camera", "camera")
    assert counts(result) == (0, 1, 0, 0)
    assert at(fake_immich, photos["camera"]) == of(CAMERA)


def test_undo_puts_everything_back(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    place(signed_in, photos["bare"], OURS, place_mark="city")
    place(signed_in, photos["camera"], OURS_2)
    result = clear(signed_in, photos, "not_camera")
    assert latest(signed_in)["batch_id"] == result["batch_id"]

    response = undo(signed_in, result["batch_id"])
    assert response.json() == {"undone": 3, "changed": 0, "failed": 0}
    assert at(fake_immich, photos["bare"]) == of(OURS)
    assert at(fake_immich, photos["camera"]) == of(OURS_2)
    assert at(fake_immich, photos["in_immich"]) == of(IN_IMMICH)
    assert fake_immich.tag_values(photos["bare"][1]) == {TAG}
    assert fake_immich.tag_values(photos["in_immich"][1]) == set()
    detail = signed_in.get(f"/api/assets/{photos['bare'][0]}").json()
    assert (detail["place_mark"], detail["can_undo"]) == ("city", True)
    assert day_places(signed_in)[photos["bare"][0]] == "steward"
    assert latest(signed_in) is None
    assert undo(signed_in, result["batch_id"]).status_code == 409


def test_undo_leaves_what_was_placed_since(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    place(signed_in, photos["bare"], OURS)
    place(signed_in, photos["bare_2"], OURS)
    result = clear(signed_in, photos, "steward")
    place(signed_in, photos["bare"], OURS_2)
    assert undo(signed_in, result["batch_id"]).json() == {"undone": 1, "changed": 1, "failed": 0}
    assert at(fake_immich, photos["bare"]) == of(OURS_2)
    assert at(fake_immich, photos["bare_2"]) == of(OURS)


def test_moved_in_immich_is_not_stewards(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    place(signed_in, photos["bare"], OURS)
    fake_immich.assets[photos["bare"][1]]["exifInfo"] |= IN_IMMICH
    # Steward has not seen it yet: what Immich has now counts.
    assert counts(clear(signed_in, photos, "steward", "bare")) == (0, 0, 1, 0)
    assert at(fake_immich, photos["bare"]) == of(IN_IMMICH)
    sync(signed_in, full=True)
    assert day_places(signed_in)[photos["bare"][0]] == "camera"
    # Placed here again: back to where it was in Immich, not to nothing.
    place(signed_in, photos["bare"], OURS_2)
    assert counts(clear(signed_in, photos, "steward", "bare")) == (0, 1, 0, 0)
    assert at(fake_immich, photos["bare"]) == of(IN_IMMICH)


def test_put_back_when_immich_keeps_null_island(
    signed_in: TestClient, fake_immich: FakeImmich, photos: Photos
) -> None:
    place(signed_in, photos["bare"], OURS)
    fake_immich.clears_null_island = False
    result = clear(signed_in, photos, "steward", "bare")
    assert counts(result) == (0, 0, 0, 1)
    assert result["batch_id"] is None
    assert at(fake_immich, photos["bare"]) == of(OURS)
    assert fake_immich.tag_values(photos["bare"][1]) == {TAG}
    assert day_places(signed_in)[photos["bare"][0]] == "steward"
    assert latest(signed_in) is None


def test_nothing_to_clear_and_what_must_be_said(signed_in: TestClient, photos: Photos) -> None:
    assert counts(clear(signed_in, photos, "steward")) == (0, 0, 2, 0)
    ids = [photos["bare"][0]]
    assert signed_in.post("/api/selection/location/clear", json={"ids": ids}).status_code == 422
    signed_in.post("/api/auth/logout")
    body = {"ids": ids, "what": "steward"}
    assert signed_in.post("/api/selection/location/clear", json=body).status_code == 401
