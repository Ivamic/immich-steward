# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user's word on how exact a location is (D-321): a rough place (a country, a region, a
city, a district) leads the photos near it in time with its circle, and is no reference for
the similar ones."""

from typing import Any

from fastapi.testclient import TestClient
from test_day import Library, _nearby_in_time, day, go_along, library, suggestion  # noqa: F401
from test_similar_search import evidence_files, similar
from test_similar_search import library as similar_library  # noqa: F401


def files_of(client: TestClient, query: str) -> list[str]:
    return [f for c in similar(client, query)["candidates"] for f in evidence_files(c)]


def mark(client: TestClient, photo: str, value: str | None) -> dict[str, Any]:
    response = client.put(f"/api/assets/{photo}/place-mark", json={"mark": value})
    assert response.status_code == 200, response.text
    detail: dict[str, Any] = response.json()
    return detail


def test_a_rough_place_widens_the_circle_of_its_neighbors(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    photo = library["IMG_0050.JPG"]
    # The Canon went along the way of the phone that day (D-336).
    go_along(signed_in)
    assert all(c["radius_m"] < 10_000 for c in _nearby_in_time(signed_in, photo)["candidates"])
    assert suggestion(day(signed_in), photo)["radius_m"] < 10_000

    assert mark(signed_in, library["PHONE_2.HEIC"], "city")["place_mark"] == "city"

    block = _nearby_in_time(signed_in, photo)
    assert max(c["radius_m"] for c in block["candidates"]) >= 10_000
    point = next(p for p in block["track"] if p["asset_id"] == library["PHONE_2.HEIC"])
    assert point["place_mark"] == "city"
    assert suggestion(day(signed_in), photo)["radius_m"] >= 10_000
    marked = {p["file_name"]: p["place_mark"] for p in day(signed_in)["photos"]}
    assert (marked["PHONE_2.HEIC"], marked["PHONE_1.HEIC"]) == ("city", None)
    # The tile says it; the gallery finds it.
    items = signed_in.get("/api/assets", params={"month": "2024-05", "place_marked": "only"})
    assert [(i["file_name"], i["place_mark"]) for i in items.json()] == [("PHONE_2.HEIC", "city")]

    # Exact again.
    assert mark(signed_in, library["PHONE_2.HEIC"], None)["place_mark"] is None
    assert suggestion(day(signed_in), photo)["radius_m"] < 10_000


def test_a_photo_without_a_location_has_no_precision(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    response = signed_in.put(
        f"/api/assets/{library['IMG_0010.JPG']}/place-mark", json={"mark": "city"}
    )
    assert response.status_code == 409
    assert response.json()["code"] == "place_mark_no_location"
    assert (
        signed_in.put(
            f"/api/assets/{library['PHONE_1.HEIC']}/place-mark", json={"mark": "street"}
        ).status_code
        == 422
    )

    chosen = [library["PHONE_1.HEIC"], library["IMG_0010.JPG"]]
    response = signed_in.put("/api/selection/place-mark", json={"ids": chosen, "mark": "region"})
    assert response.json()["changed"] == 1
    items = signed_in.get("/api/assets", params={"month": "2024-05", "place_marked": "only"})
    assert [i["file_name"] for i in items.json()] == ["PHONE_1.HEIC"]


def test_the_precision_is_given_with_the_place_and_undone_with_it(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    photo = library["IMG_0050.JPG"]
    place = {"latitude": 42.0, "longitude": 19.0, "place_mark": "district"}
    response = signed_in.put(f"/api/assets/{photo}/location", json=place)
    assert response.status_code == 200, response.text
    assert response.json()["place_mark"] == "district"

    undone = signed_in.post(f"/api/assets/{photo}/location/undo")
    assert undone.status_code == 200, undone.text
    assert undone.json()["place_mark"] is None

    chosen = [library["IMG_0010.JPG"], library["IMG_0201.JPG"]]
    written = signed_in.post(
        "/api/selection/location",
        json={"ids": chosen, "latitude": 42.0, "longitude": 19.0, "place_mark": "country"},
    )
    assert written.status_code == 200, written.text
    items = signed_in.get("/api/assets", params={"month": "2024-05", "place_marked": "only"})
    assert sorted(i["file_name"] for i in items.json()) == ["IMG_0010.JPG", "IMG_0201.JPG"]


def test_a_rough_place_is_no_reference_for_similar_photos(
    signed_in: TestClient,
    similar_library: dict[str, str],  # noqa: F811
) -> None:
    query = similar_library["query.jpg"]
    assert "kotor.jpg" in files_of(signed_in, query)

    mark(signed_in, similar_library["kotor.jpg"], "region")

    files = files_of(signed_in, query)
    assert "kotor.jpg" not in files
    assert "kotor-near.jpg" in files
