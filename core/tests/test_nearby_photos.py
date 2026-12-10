# SPDX-License-Identifier: AGPL-3.0-or-later
"""The account's own photos near a point, compared with the photo point by point (D-318)."""

import math
from typing import Any
from uuid import UUID

import pytest
from conftest import FakeImmich, sync
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_embeddings import encoded, run_module, start_worker
from test_similar_search import QUERY, similar, similar_to_query
from test_worker_api import db_call

from steward import nearby as nearby_photos
from steward import worker_queue
from steward.models import Asset, DetailMatch, Job

POINT = {"latitude": 35.0, "longitude": 139.0}


def near(north_m: float, east_m: float = 0.0) -> dict[str, float]:
    east = east_m / (111_195 * math.cos(math.radians(POINT["latitude"])))
    return {
        "latitude": POINT["latitude"] + north_m / 111_195,
        "longitude": POINT["longitude"] + east,
    }


Library = dict[str, str]


@pytest.fixture
def library(signed_in: TestClient, fake_immich: FakeImmich) -> Library:
    """File name -> local id: a photo without a location and photos around the point."""
    photos: dict[str, tuple[dict[str, float], float | None]] = {
        "query.jpg": ({}, 1.0),
        "near-100.jpg": (near(100), 0.3),
        "near-200.jpg": (near(-200), 0.6),
        # Inside the square around the circle, outside the circle (283 m).
        "corner.jpg": (near(200, 200), 0.8),
        "far-400.jpg": (near(400), 0.9),
        "no-vector.jpg": (near(50), None),
        # Nearer than the others, another place by its look (the next room).
        "next-room.jpg": (near(30), 0.05),
        "marked.jpg": (near(80), 0.95),
    }
    for hour, (file_name, (exif, _)) in enumerate(photos.items()):
        fake_immich.add_asset(
            taken=f"2024-05-01T{10 + hour}:00:00", originalFileName=file_name, exif=exif
        )
    sync(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    ids = {item["file_name"]: item["id"] for item in items}
    worker = start_worker(signed_in)
    for index, (file_name, (_, similarity)) in enumerate(photos.items(), start=1):
        if similarity is None:
            continue
        vector = QUERY if file_name == "query.jpg" else similar_to_query(similarity, index)
        assert run_module(
            signed_in, worker, ids[file_name], {"embedding": encoded(vector)}
        ).is_success
    assert signed_in.post("/api/groups/trash-photos", json={"ids": [ids["marked.jpg"]]}).is_success
    return ids


def nearby(client: TestClient, asset_id: str, point: dict[str, float] = POINT) -> dict[str, Any]:
    response = client.get(f"/api/nearby/{asset_id}", params=point)
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


def files(found: dict[str, Any]) -> list[str]:
    return [p["file_name"] for p in found["photos"]]


def compared(
    client: TestClient,
    photo: str,
    other: str,
    inliers: int,
    lines: list[Any],
    mask_key: str | None = "person+animal:6",
) -> None:
    """The answer of a worker about the pair, as kept for the photo it was asked about: with the
    masks of the account now unless `mask_key` says otherwise (None: before masks existed)."""

    async def work(db: Any) -> None:
        db.add(
            DetailMatch(
                asset_id=UUID(photo),
                other_id=UUID(other),
                matches=inliers * 2,
                inliers=inliers,
                lines=lines,
                module_version="1",
                mask_key=mask_key,
            )
        )
        await db.commit()

    db_call(client, work)


def detail_jobs(client: TestClient, asset_id: str) -> list[dict[str, Any]]:
    async def work(db: Any) -> list[dict[str, Any]]:
        jobs = await db.scalars(select(Job).where(Job.module_id == "details"))
        return [
            {"others": job.payload.get("others"), "priority": job.priority}
            for job in jobs
            if job.payload.get("asset_id") == asset_id
        ]

    found: list[dict[str, Any]] = db_call(client, work)
    return found


def test_the_photos_within_the_radius_nearest_first(
    signed_in: TestClient, library: Library
) -> None:
    found = nearby(signed_in, library["query.jpg"])

    # Not the photo itself, not beyond the circle (also in the corners of the square), not one
    # marked as showing no sign of a place; the nearest first, not the most alike (those were
    # compared among the similar photos), but those alike before the others.
    assert files(found) == ["near-100.jpg", "near-200.jpg", "next-room.jpg", "no-vector.jpg"]
    assert [p["alike"] for p in found["photos"]] == [True, True, False, False]
    assert (found["status"], found["radius_m"], found["total"], found["left"]) == (
        "none",
        250.0,
        4,
        0,
    )
    second = found["photos"][1]
    assert second["distance_m"] == pytest.approx(200, abs=1)
    assert second["similarity"] == pytest.approx(0.6, abs=0.01)
    assert (second["details"], second["confirmed"], second["lines"]) == (None, False, [])
    assert found["photos"][3]["similarity"] is None


def test_a_photo_without_its_vector_gets_the_nearest_first(
    signed_in: TestClient, library: Library
) -> None:
    found = nearby(signed_in, library["no-vector.jpg"])

    # Nothing to tell the alike by: all of them are.
    assert files(found) == ["next-room.jpg", "near-100.jpg", "near-200.jpg"]
    assert all(p["alike"] for p in found["photos"])
    assert all(p["similarity"] is None for p in found["photos"])


def test_another_point_another_set(signed_in: TestClient, library: Library) -> None:
    found = nearby(signed_in, library["query.jpg"], near(290))

    # 110, 190, 219 and 240 m away.
    assert files(found) == ["far-400.jpg", "near-100.jpg", "corner.jpg", "no-vector.jpg"]


def test_the_radius_is_the_accounts(signed_in: TestClient, library: Library) -> None:
    assert signed_in.put("/api/settings", json={"nearby_radius_m": 500}).is_success

    found = nearby(signed_in, library["query.jpg"])

    assert (found["radius_m"], found["total"]) == (500.0, 6)
    assert files(found) == [
        "near-100.jpg",
        "near-200.jpg",
        "corner.jpg",
        "far-400.jpg",
        "next-room.jpg",
        "no-vector.jpg",
    ]
    # Only the choices the settings show.
    assert signed_in.put("/api/settings", json={"nearby_radius_m": 300}).status_code == 422
    assert signed_in.put("/api/settings", json={"nearby_batch": 100}).status_code == 422


def test_the_compared_photos_then_a_batch_of_the_others(
    signed_in: TestClient, library: Library
) -> None:
    query = library["query.jpg"]
    compared(signed_in, query, library["near-100.jpg"], 30, [])

    async def work(db: Any) -> nearby_photos.Around:
        asset = await db.get(Asset, UUID(query))
        return await nearby_photos.around(db, asset, POINT["latitude"], POINT["longitude"], batch=1)

    found: nearby_photos.Around = db_call(signed_in, work)

    assert [p.file_name for p in found.photos] == ["near-100.jpg", "near-200.jpg"]
    assert (found.total, found.left) == (4, 2)


def test_compare_queues_the_photos_not_compared_yet_ahead_of_the_background(
    signed_in: TestClient, library: Library
) -> None:
    query = library["query.jpg"]
    compared(signed_in, query, library["near-100.jpg"], 30, [])

    response = signed_in.post(f"/api/nearby/{query}/compare", json=POINT)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "queued"
    assert detail_jobs(signed_in, query) == [
        {
            "others": [
                library["near-200.jpg"],
                library["next-room.jpg"],
                library["no-vector.jpg"],
            ],
            "priority": worker_queue.PRIORITY_USER,
        }
    ]


def test_nothing_left_to_compare_queues_nothing(signed_in: TestClient, library: Library) -> None:
    query = library["query.jpg"]
    for name in ("near-100.jpg", "near-200.jpg", "next-room.jpg", "no-vector.jpg"):
        compared(signed_in, query, library[name], 20, [])

    assert signed_in.post(f"/api/nearby/{query}/compare", json=POINT).json()["status"] == "none"
    assert detail_jobs(signed_in, query) == []


def test_the_answer_shows_with_its_points_seen_from_the_photo(
    signed_in: TestClient, library: Library
) -> None:
    query = library["query.jpg"]
    compared(signed_in, query, library["near-200.jpg"], 150, [[0.1, 0.2, 0.3, 0.4]])
    # Asked about the other photo: the same pairs, the other way round.
    compared(signed_in, library["near-100.jpg"], query, 40, [[0.5, 0.6, 0.7, 0.8]])

    photos = {p["file_name"]: p for p in nearby(signed_in, query)["photos"]}

    assert (photos["near-200.jpg"]["details"], photos["near-200.jpg"]["confirmed"]) == (150, True)
    assert photos["near-200.jpg"]["lines"] == [[0.1, 0.2, 0.3, 0.4]]
    assert (photos["near-100.jpg"]["details"], photos["near-100.jpg"]["confirmed"]) == (40, False)
    assert photos["near-100.jpg"]["lines"] == [[0.7, 0.8, 0.5, 0.6]]


def test_a_photo_near_the_point_confirmed_by_details_is_a_similar_suggestion(
    signed_in: TestClient, library: Library
) -> None:
    query = library["query.jpg"]
    # Without a vector it is never among the most similar photos.
    assert "no-vector.jpg" not in str(similar(signed_in, query))
    compared(signed_in, query, library["no-vector.jpg"], 150, [])

    first = similar(signed_in, query)["candidates"][0]

    assert first["evidence"]["confirmed"] is True
    assert first["evidence"]["neighbors"][0]["file_name"] == "no-vector.jpg"
    assert first["latitude"] == pytest.approx(near(50)["latitude"])


def test_a_confirmed_photo_marked_later_suggests_nothing(
    signed_in: TestClient, library: Library
) -> None:
    query = library["query.jpg"]
    compared(signed_in, query, library["no-vector.jpg"], 150, [])
    assert signed_in.post(
        "/api/groups/trash-photos", json={"ids": [library["no-vector.jpg"]]}
    ).is_success

    assert "no-vector.jpg" not in str(similar(signed_in, query))


def test_only_the_accounts_own_photo(signed_in: TestClient, library: Library) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert signed_in.get(f"/api/nearby/{missing}", params=POINT).status_code == 404
    assert (
        signed_in.get(
            f"/api/nearby/{library['query.jpg']}", params={"latitude": 91, "longitude": 0}
        ).status_code
        == 422
    )


def test_a_pair_compared_before_the_masks_is_compared_again(
    signed_in: TestClient, library: Library
) -> None:
    query = library["query.jpg"]
    compared(signed_in, query, library["near-100.jpg"], 20, [])
    # Before masks existed: strong enough that the masks may change the answer; a weak one not.
    compared(signed_in, query, library["near-200.jpg"], 66, [], mask_key=None)
    compared(signed_in, query, library["no-vector.jpg"], 30, [], mask_key=None)

    found = nearby(signed_in, query)
    photos = {p["file_name"]: p for p in found["photos"]}
    assert [photos[n]["recheck"] for n in ("near-100.jpg", "near-200.jpg", "no-vector.jpg")] == [
        False,
        True,
        False,
    ]
    assert photos["near-200.jpg"]["details"] == 66

    assert signed_in.post(f"/api/nearby/{query}/compare", json=POINT).is_success
    assert detail_jobs(signed_in, query)[0]["others"] == [
        library["near-200.jpg"],
        library["next-room.jpg"],
    ]
