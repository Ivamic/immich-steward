# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user's word on the date of a photo (D-320): wrong, or right only to the day, month or
year; such a photo is no neighbor in time."""

from typing import Any

from conftest import sync
from fastapi.testclient import TestClient
from test_day import (  # noqa: F401
    FAST_S,
    Library,
    _nearby_in_time,
    _nearby_marks,
    day,
    library,
    photos,
    shift,
)
from test_partners import add_photo, partner, partners_list, select_account  # noqa: F401


def mark(client: TestClient, photo: str, value: str | None) -> dict[str, Any]:
    response = client.put(f"/api/assets/{photo}/date-mark", json={"mark": value})
    assert response.status_code == 200, response.text
    detail: dict[str, Any] = response.json()
    return detail


def test_a_photo_with_a_wrong_date_is_no_neighbor(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    names = {v: k for k, v in library.items()}
    photo = library["IMG_0050.JPG"]
    before = next(p for p in _nearby_in_time(signed_in, photo)["track"] if p["role"] == "before")
    assert names[before["asset_id"]] == "PHONE_2.HEIC"
    assert _nearby_marks(signed_in)["IMG_0050.JPG"] == "other_camera"

    detail = mark(signed_in, library["PHONE_2.HEIC"], "wrong")

    assert detail["date_mark"] == "wrong"
    track = _nearby_in_time(signed_in, photo)["track"]
    assert library["PHONE_2.HEIC"] not in {p["asset_id"] for p in track}
    # Within 15 minutes of nobody else.
    assert _nearby_marks(signed_in)["IMG_0050.JPG"] is None
    # As recorded again.
    assert mark(signed_in, library["PHONE_2.HEIC"], None)["date_mark"] is None
    assert _nearby_marks(signed_in)["IMG_0050.JPG"] == "other_camera"


def test_a_photo_with_a_rough_date_has_no_neighbors(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    photo = library["IMG_0050.JPG"]
    mark(signed_in, photo, "month")

    block = _nearby_in_time(signed_in, photo)
    assert (block["track"], block["note"]) == ([], "date_marked")
    assert _nearby_marks(signed_in)["IMG_0050.JPG"] is None
    chosen = signed_in.post("/api/selection/suggestions", json={"ids": [photo]}).json()
    assert next(m for m in chosen if m["module"] == "time_neighbors")["note"] == "date_marked"
    # The tile says it; the gallery finds it.
    items = signed_in.get("/api/assets", params={"month": "2024-05", "date_marked": "only"})
    assert [i["date_mark"] for i in items.json()] == ["month"]


def test_the_day_shows_a_photo_right_to_the_day_apart(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    mark(signed_in, library["IMG_0050.JPG"], "day")
    mark(signed_in, library["IMG_0201.JPG"], "year")

    found = day(signed_in)

    assert "IMG_0050.JPG" not in photos(found)
    assert [p["file_name"] for p in found["rough"]] == ["IMG_0050.JPG"]
    assert found["rough"][0]["item"]["date_mark"] == "day"
    assert all(s["asset_id"] != library["IMG_0050.JPG"] for s in found["suggestions"])
    assert found["undated"] == 1
    assert "IMG_0201.JPG" not in photos(found)


def test_the_dates_of_the_chosen_photos(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    ids = [library["IMG_0050.JPG"], library["IMG_0010.JPG"]]

    response = signed_in.put("/api/selection/date-mark", json={"ids": ids, "mark": "wrong"})
    assert response.json() == {"changed": 2}
    again = signed_in.put("/api/selection/date-mark", json={"ids": ids, "mark": "wrong"})
    assert again.json() == {"changed": 0}
    bad = signed_in.put("/api/selection/date-mark", json={"ids": ids, "mark": "week"})
    assert bad.status_code == 422

    items = signed_in.get("/api/assets", params={"month": "2024-05", "date_marked": "only"})
    assert sorted(i["file_name"] for i in items.json()) == ["IMG_0010.JPG", "IMG_0050.JPG"]
    # The Day opens on the latest photo without a location that has a day.
    assert signed_in.get("/api/day").json() == {"day": "2024-05-15"}


def fix(client: TestClient, photo: str, value: str | None, at: str | None) -> Any:
    return client.put(f"/api/assets/{photo}/date-mark", json={"mark": value, "fixed_at": at})


def test_a_date_set_right_lays_the_photo_on_it_without_the_shift_of_its_camera(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    photo = library["IMG_0010.JPG"]
    # Of May 10 by the clock of the Canon; it was taken on May 14 at 10:30.
    response = fix(signed_in, photo, "exact", "2024-05-14T10:30:00")
    assert response.status_code == 200, response.text
    detail = response.json()
    assert (detail["date_mark"], detail["date_fixed_from"]) == ("exact", "2024-05-10T12:00:00")
    # The Canon is 67 minutes fast: its photos are shifted, not this one.
    shift(signed_in, None, None, -FAST_S)
    found = photos(day(signed_in))
    assert found["IMG_0010.JPG"]["time"] == "2024-05-14T10:30:00"
    assert (found["IMG_0010.JPG"]["shift_s"], found["IMG_0010.JPG"]["fixed"]) == (0, True)
    assert found["IMG_0050.JPG"]["shift_s"] == -FAST_S
    # A time as any: offered a point on the way, with neighbors.
    assert any(s["asset_id"] == photo for s in day(signed_in)["suggestions"])
    assert _nearby_in_time(signed_in, photo)["note"] is None

    # The sync keeps it, whatever Immich has.
    sync(signed_in)
    assert photos(day(signed_in))["IMG_0010.JPG"]["time"] == "2024-05-14T10:30:00"

    # Put back: the clock it had, of its day again.
    detail = fix(signed_in, photo, None, None).json()
    assert (detail["date_mark"], detail["date_fixed_from"]) == (None, None)
    assert "IMG_0010.JPG" not in photos(day(signed_in))
    assert "IMG_0010.JPG" in photos(day(signed_in, "2024-05-10"))


def test_a_date_set_right_to_the_month_keeps_the_time_of_day(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    photo = library["IMG_0200.JPG"]
    assert fix(signed_in, photo, "exact", None).status_code == 422
    assert fix(signed_in, photo, "wrong", "2023-03-20T10:00:00").status_code == 422
    assert fix(signed_in, photo, "month", "2023-03-20T10:00:00").status_code == 200
    items = signed_in.get("/api/assets", params={"month": "2023-03"}).json()
    assert [(i["date_mark"], i["local_taken_at"]) for i in items] == [
        ("month", "2023-03-01T15:00:00")
    ]
    # Set again, to the day: from the clock it had first.
    fix(signed_in, photo, "day", "2023-03-21T00:00:00")
    detail = signed_in.get(f"/api/assets/{photo}").json()
    assert detail["date_fixed_from"] == "2024-05-14T15:00:00"
    assert detail["local_taken_at"] == "2023-03-21T15:00:00"
