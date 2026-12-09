# SPDX-License-Identifier: AGPL-3.0-or-later
import uuid
from typing import Any

import pytest
from conftest import FakeImmich, sync
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_worker_api import db_call

from steward.models import Asset

GPS = {"latitude": 42.4, "longitude": 19.26}


@pytest.fixture
def library(signed_in: TestClient, fake_immich: FakeImmich) -> dict[str, str]:
    ids = {
        "may_gps": fake_immich.add_asset(taken="2024-05-03T12:00:00", exif=GPS),
        "may_late": fake_immich.add_asset(taken="2024-05-31T23:59:59"),
        "june": fake_immich.add_asset(taken="2024-06-01T00:00:00"),
        "june_video": fake_immich.add_asset(taken="2024-06-15T08:00:00", type="VIDEO"),
        "old_phone": fake_immich.add_asset(
            taken="2009-08-01T10:00:00", exif={"make": "SonyEricsson", "model": "K800i"}
        ),
        "archived": fake_immich.add_asset(taken="2024-06-20T10:00:00", visibility="archive"),
        "trashed": fake_immich.add_asset(taken="2024-06-21T10:00:00", isTrashed=True),
    }
    fake_immich.add_album("Summer", [ids["june"], ids["june_video"]])
    sync(signed_in)
    return ids


def months(client: TestClient, **params: Any) -> dict[str, int]:
    response = client.get("/api/assets/months", params=params)
    assert response.status_code == 200
    return {bucket["month"]: bucket["count"] for bucket in response.json()}


def month(client: TestClient, value: str, **params: Any) -> list[dict[str, Any]]:
    response = client.get("/api/assets", params={"month": value, **params})
    assert response.status_code == 200
    items: list[dict[str, Any]] = response.json()
    return items


@pytest.mark.usefixtures("library")
def test_month_buckets_and_filters(signed_in: TestClient) -> None:
    # Newest first; archived and trashed assets are hidden by default.
    assert list(months(signed_in).items()) == [("2024-06", 2), ("2024-05", 2), ("2009-08", 1)]
    assert months(signed_in, archived=True)["2024-06"] == 3
    assert months(signed_in, archived="with")["2024-06"] == 3
    # Only the archive: the timeline goes.
    assert months(signed_in, archived="only") == {"2024-06": 1}
    assert signed_in.get("/api/assets/months", params={"archived": "all"}).status_code == 422
    assert months(signed_in, show="with") == {"2024-05": 1}
    assert sum(months(signed_in, show="todo").values()) == 4
    assert sum(months(signed_in, show=["todo", "with"]).values()) == 5
    assert months(signed_in, type="video") == {"2024-06": 1}
    assert months(signed_in, date_from="2024-05-31", date_to="2024-06-01") == {
        "2024-06": 1,
        "2024-05": 1,
    }


@pytest.mark.usefixtures("library")
def test_months_count_their_days(signed_in: TestClient) -> None:
    buckets = signed_in.get("/api/assets/months").json()
    # May has a photo on the 31st and one on the 3rd: two days, newest first.
    assert {b["month"]: b["days"] for b in buckets}["2024-05"] == [1, 1]
    assert all(sum(b["days"]) == b["count"] for b in buckets)


@pytest.mark.usefixtures("library")
def test_month_items_are_bounded_by_local_time(signed_in: TestClient) -> None:
    may = month(signed_in, "2024-05")
    assert [item["local_taken_at"] for item in may] == [
        "2024-05-31T23:59:59",
        "2024-05-03T12:00:00",
    ]
    assert [item["has_location"] for item in may] == [False, True]
    assert signed_in.get("/api/assets", params={"month": "2024-13"}).status_code == 422


@pytest.mark.usefixtures("library")
def test_filter_options_and_camera_album_filters(signed_in: TestClient) -> None:
    options = signed_in.get("/api/assets/filter-options").json()
    cameras = {c["model"]: c for c in options["cameras"]}
    assert cameras["EOS 300D"]["count"] == 5  # archived assets count, trashed do not
    assert options["albums"][0]["name"] == "Summer"
    assert options["albums"][0]["count"] == 2
    assert set(options["failed_modules"]) == {
        "geoclip",
        "similar",
        "details",
        "orientation",
        "objects",
        "street",
    }

    assert months(signed_in, camera=cameras["K800i"]["value"]) == {"2009-08": 1}
    assert months(signed_in, album=options["albums"][0]["id"]) == {"2024-06": 2}
    # Several cameras at once, the unknown one among them; photos in no album (D-289).
    both = [cameras["K800i"]["value"], cameras["EOS 300D"]["value"]]
    assert sum(months(signed_in, camera=both).values()) == 5
    assert months(signed_in, album="none") == {"2024-05": 2, "2009-08": 1}
    assert signed_in.get("/api/assets/months", params={"album": "some"}).status_code == 422


def test_fullsize_falls_back_to_preview_without_download_permission(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, str]
) -> None:
    asset_id = month(signed_in, "2024-05")[0]["id"]
    url = f"/api/assets/{asset_id}/thumbnail"
    response = signed_in.get(url, params={"size": "fullsize"})
    assert response.status_code == 200
    assert response.content.endswith(b":preview")

    fake_immich.permissions.append("asset.download")
    response = signed_in.get(url, params={"size": "fullsize"}, headers={"if-none-match": "x"})
    assert response.content == b"original"


def test_thumbnail_proxy_with_etag(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, str]
) -> None:
    asset_id = month(signed_in, "2024-05")[1]["id"]
    response = signed_in.get(f"/api/assets/{asset_id}/thumbnail", params={"size": "preview"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    assert response.content == f"image:{library['may_gps']}:preview".encode()
    assert "private" in response.headers["cache-control"]

    cached = signed_in.get(
        f"/api/assets/{asset_id}/thumbnail",
        params={"size": "preview"},
        headers={"if-none-match": response.headers["etag"]},
    )
    assert cached.status_code == 304
    assert fake_immich.thumbnail_requests == 1


def test_other_accounts_assets_are_invisible(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, str]
) -> None:
    asset_id = month(signed_in, "2024-05")[0]["id"]
    signed_in.post("/api/auth/logout")
    other = FakeImmich()
    fake_immich.user_id = other.user_id  # the same key now belongs to another Immich user
    assert signed_in.post("/api/auth/login", json={"api_key": "valid-key"}).status_code == 200

    assert months(signed_in) == {}
    assert signed_in.get(f"/api/assets/{asset_id}/thumbnail").status_code == 404


def asset_id_of(client: TestClient, month_value: str, index: int = 0) -> str:
    return str(month(client, month_value)[index]["id"])


@pytest.mark.usefixtures("library")
def test_detail_and_neighbors_follow_the_filter(signed_in: TestClient) -> None:
    newest_june = asset_id_of(signed_in, "2024-06")
    detail = signed_in.get(f"/api/assets/{newest_june}").json()
    assert detail["type"] == "VIDEO"
    assert [(a["name"], a["can_change_photos"]) for a in detail["albums"]] == [("Summer", True)]
    assert detail["review_status"] == "new"
    assert detail["previous_id"] is None  # newest photo of the library

    # Walk the whole gallery with "next": newest to oldest, archived and trashed excluded.
    seen, current = [], newest_june
    while current:
        seen.append(current)
        current = signed_in.get(f"/api/assets/{current}").json()["next_id"]
    assert len(seen) == 5

    # Under a filter, neighbors skip photos that do not match it.
    with_location = signed_in.get(f"/api/assets/{newest_june}", params={"show": "with"}).json()
    may_gps = signed_in.get(f"/api/assets/{with_location['next_id']}").json()
    assert may_gps["latitude"] == pytest.approx(42.4)


@pytest.mark.usefixtures("library")
def test_oldest_first(signed_in: TestClient) -> None:
    oldest = {"order": "oldest"}
    assert list(months(signed_in, **oldest)) == ["2009-08", "2024-05", "2024-06"]
    buckets = signed_in.get("/api/assets/months", params=oldest).json()
    june = next(b for b in buckets if b["month"] == "2024-06")
    assert june["days"] == [1, 1]
    times = [item["local_taken_at"] for item in month(signed_in, "2024-05", **oldest)]
    assert times == ["2024-05-03T12:00:00", "2024-05-31T23:59:59"]

    # Paging through goes the same way: from the oldest photo to the newest.
    first = asset_id_of(signed_in, "2009-08")
    assert signed_in.get(f"/api/assets/{first}", params=oldest).json()["previous_id"] is None
    seen, current = [], first
    while current:
        seen.append(current)
        current = signed_in.get(f"/api/assets/{current}", params=oldest).json()["next_id"]
    newest = asset_id_of(signed_in, "2024-06")
    assert len(seen) == 5
    assert seen[-1] == newest
    assert signed_in.get("/api/assets/months", params={"order": "up"}).status_code == 422


@pytest.mark.usefixtures("library")
def test_review_status_moves_photo_between_views(signed_in: TestClient) -> None:
    june = asset_id_of(signed_in, "2024-06", 1)
    todo_before = sum(months(signed_in, show="todo").values())

    response = signed_in.put(f"/api/assets/{june}/review", json={"status": "not_applicable"})
    assert response.json()["review_status"] == "not_applicable"
    assert sum(months(signed_in, show="todo").values()) == todo_before - 1
    assert months(signed_in, show="not_applicable") == {"2024-06": 1}

    signed_in.put(f"/api/assets/{june}/review", json={"status": "skipped"})
    assert months(signed_in, show="skipped") == {"2024-06": 1}
    assert months(signed_in, show="not_applicable") == {}

    signed_in.put(f"/api/assets/{june}/review", json={"status": "new"})
    assert sum(months(signed_in, show="todo").values()) == todo_before
    bad = signed_in.put(f"/api/assets/{june}/review", json={"status": "confirmed"})
    assert bad.status_code == 422


def test_review_status_survives_sync(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, str]
) -> None:
    june = asset_id_of(signed_in, "2024-06", 1)
    signed_in.put(f"/api/assets/{june}/review", json={"status": "skipped"})
    sync(signed_in, full=True)
    assert signed_in.get(f"/api/assets/{june}").json()["review_status"] == "skipped"


def test_orientation_media_and_the_counts_of_what_to_do(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    """Sides as Immich shows them (turned by EXIF), within 3 % a square; the media fields a
    sync keeps; the numbers of "what to do" under the other filters (D-289)."""
    fake_immich.add_asset(width=4000, height=3000, exif=GPS)
    fake_immich.add_asset(width=3000, height=4000, livePhotoVideoId=str(uuid.uuid4()))
    fake_immich.add_asset(width=1000, height=1020, exif={"projectionType": "EQUIRECTANGULAR"})
    fake_immich.add_asset(type="VIDEO", width=1920, height=1080, duration="0:01:02.500000")
    fake_immich.add_asset()  # sides unknown
    sync(signed_in)
    every = ["todo", "with", "skipped", "not_applicable"]

    def found(*orientation: str) -> int:
        return sum(months(signed_in, show=every, orientation=list(orientation)).values())

    assert (found("landscape"), found("portrait"), found("square")) == (2, 1, 1)
    assert found("portrait", "square") == 2
    assert found() == 5
    bad = signed_in.get("/api/assets/months", params={"orientation": "round"})
    assert bad.status_code == 422

    items = {item["id"]: item for item in month(signed_in, "2024-05", show=every)}

    async def media(db: Any) -> list[tuple[Any, ...]]:
        rows = await db.execute(
            select(Asset.type, Asset.duration_s, Asset.live_video_id, Asset.projection).order_by(
                Asset.width
            )
        )
        return [tuple(row) for row in rows]

    stored = db_call(signed_in, media)
    assert ("VIDEO", 62.5, None, None) in stored
    assert ("IMAGE", None, None, "EQUIRECTANGULAR") in stored
    assert sum(1 for row in stored if row[2] is not None) == 1
    assert len(items) == 5
    shown = {
        (item["type"], item["duration_s"], item["live"], item["spherical"], item["width"])
        for item in items.values()
    }
    assert shown == {
        ("IMAGE", None, False, False, None),
        ("IMAGE", None, False, False, 4000),
        ("IMAGE", None, False, True, 1000),
        ("IMAGE", None, True, False, 3000),
        ("VIDEO", 62.5, False, False, 1920),
    }

    # The card shows a 360 degree photo as a sphere.
    sphere = next(i for i, item in items.items() if item["spherical"])
    flat = next(i for i, item in items.items() if not item["spherical"])
    assert signed_in.get(f"/api/assets/{sphere}").json()["spherical"] is True
    assert signed_in.get(f"/api/assets/{flat}").json()["spherical"] is False

    counts = signed_in.get("/api/assets/counts", params={"show": "todo"}).json()
    assert counts == {"all": 5, "todo": 4, "with": 1, "skipped": 0, "not_applicable": 0}
    landscape = signed_in.get("/api/assets/counts", params={"orientation": "landscape"}).json()
    assert (landscape["all"], landscape["with"]) == (2, 1)


def test_the_filters_of_360_degree_and_live_photos(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    """ "360°" and "Live Photo" keep those photos alone or leave them out, in the gallery and on
    the map, as their marks on the tiles say."""
    fake_immich.add_asset(width=4000, height=3000)
    fake_immich.add_asset(livePhotoVideoId=str(uuid.uuid4()))
    fake_immich.add_asset(exif={"projectionType": "EQUIRECTANGULAR"})
    fake_immich.add_asset(exif={"projectionType": "equirectangular"})
    fake_immich.add_asset(type="VIDEO", duration="0:00:05.000000")
    sync(signed_in)
    every = ["todo", "with", "skipped", "not_applicable"]

    def found(**marks: str) -> int:
        return sum(months(signed_in, show=every, **marks).values())

    assert (found(spherical="only"), found(spherical="without")) == (2, 3)
    assert (found(live="only"), found(live="without")) == (1, 4)
    assert found(spherical="only", live="only") == 0
    assert found(spherical="false", live="false") == 5
    kept = month(signed_in, "2024-05", show=every, spherical="only")
    assert [item["spherical"] for item in kept] == [True, True]
    assert [item["live"] for item in month(signed_in, "2024-05", show=every, live="only")] == [True]
    world = {"south": -90, "west": -180, "north": 90, "east": 180, "zoom": 2}
    for mark in ("spherical", "live"):
        answer = signed_in.get("/api/assets/map/cells", params={**world, mark: "only"})
        assert answer.status_code == 200


def test_immich_stacks(signed_in: TestClient, fake_immich: FakeImmich) -> None:
    """Every sync reads the Immich stacks whole; the filter keeps the stacked photos alone or
    leaves them out. Without stack.read no photo is in a stack, and the options say so."""
    raw, jpeg, other, alone = (fake_immich.add_asset() for _ in range(4))
    every = ["todo", "with", "skipped", "not_applicable"]

    def found(stacked: str) -> int:
        return sum(months(signed_in, show=every, stacked=stacked).values())

    def readable() -> bool:
        return bool(signed_in.get("/api/assets/filter-options").json()["stacks_readable"])

    async def stacked(db: Any) -> set[tuple[str, bool]]:
        rows = await db.execute(
            select(Asset.immich_id, Asset.stack_primary).where(Asset.stack_id.is_not(None))
        )
        return {(str(immich_id), primary) for immich_id, primary in rows}

    fake_immich.stacks = [[jpeg, raw, other]]
    sync(signed_in)
    assert not readable()
    assert found("only") == 0
    assert db_call(signed_in, stacked) == set()

    fake_immich.permissions = [*fake_immich.permissions, "stack.read"]
    sync(signed_in)
    assert readable()
    assert db_call(signed_in, stacked) == {(jpeg, True), (raw, False), (other, False)}
    assert (found("only"), found("without"), found("false")) == (3, 1, 4)
    world: dict[str, str | int] = {
        "south": -90,
        "west": -180,
        "north": 90,
        "east": 180,
        "zoom": 2,
        "stacked": "only",
    }
    assert signed_in.get("/api/assets/map/cells", params=world).status_code == 200

    # Taken apart and made anew, without a change of the photos themselves.
    fake_immich.stacks = [[raw, jpeg]]
    sync(signed_in)
    assert db_call(signed_in, stacked) == {(raw, True), (jpeg, False)}
    assert found("without") == 2

    fake_immich.permissions = [p for p in fake_immich.permissions if p != "stack.read"]
    sync(signed_in)
    assert not readable()
    assert found("only") == 0
    del alone


def test_a_stack_as_one_photo(signed_in: TestClient, fake_immich: FakeImmich) -> None:
    """With the stacks as one photo (D-312) a stack is one tile: the photo Immich shows for it
    when it is in the filter, otherwise the first that is, with how many it stands for; the
    months count it once, the card goes from stack to stack and lists its photos."""
    fake_immich.permissions = [*fake_immich.permissions, "stack.read"]
    jpeg = fake_immich.add_asset(taken="2024-05-03T10:00:00", originalFileName="a.jpg")
    raw = fake_immich.add_asset(taken="2024-05-03T10:00:00", originalFileName="a.dng")
    other = fake_immich.add_asset(taken="2024-05-02T10:00:00", originalFileName="b.jpg")
    alone = fake_immich.add_asset(taken="2024-05-01T10:00:00", originalFileName="c.jpg")
    fake_immich.stacks = [[jpeg, raw, other]]
    sync(signed_in)
    every = ["todo", "with", "skipped", "not_applicable"]

    assert months(signed_in, show=every) == {"2024-05": 4}
    assert months(signed_in, show=every, stacks="one") == {"2024-05": 2}
    tiles = month(signed_in, "2024-05", show=every, stacks="one")
    assert [(t["file_name"], t["stack_count"]) for t in tiles] == [("a.jpg", 3), ("c.jpg", None)]
    assert all(t["stacked"] for t in month(signed_in, "2024-05", show=every)[:3])
    assert all(t["stack_count"] is None for t in month(signed_in, "2024-05", show=every))

    # The photo Immich shows has a location, the others none: the stack stands in the work
    # filter by the first of them that has none.
    ids = {t["file_name"]: t["id"] for t in month(signed_in, "2024-05", show=every)}
    placed = signed_in.put(
        f"/api/assets/{ids['a.jpg']}/location", json={"latitude": 1.0, "longitude": 2.0}
    )
    assert placed.status_code == 200
    todo = month(signed_in, "2024-05", show=["todo"], stacks="one")
    assert [(t["file_name"], t["stack_count"]) for t in todo] == [("a.dng", 2), ("c.jpg", None)]

    # The card: from the stack to the next photo, and the photos of the stack.
    card = signed_in.get(f"/api/assets/{ids['a.jpg']}", params={"show": every, "stacks": "one"})
    assert card.json()["next_id"] == ids["c.jpg"]
    frames = card.json()["stack"]
    assert [(f["file_name"], f["primary"], f["has_location"]) for f in frames] == [
        ("a.jpg", True, True),
        ("a.dng", False, False),
        ("b.jpg", False, False),
    ]
    lonely = signed_in.get(f"/api/assets/{ids['c.jpg']}").json()
    assert lonely["stack"] == []
    del alone


def test_years_and_the_owner_of_a_shared_album(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, str]
) -> None:
    """The years of the period filter; a shared album says whose it is (D-289)."""
    other = str(uuid.uuid4())
    fake_immich.add_album(
        "Trip",
        [library["june"]],
        shared=True,
        owner={"name": "Anna"},
        albumUsers=[
            {"user": {"id": other}, "role": "owner"},
            {"user": {"id": str(fake_immich.user_id)}, "role": "viewer"},
        ],
    )
    sync(signed_in)
    options = signed_in.get("/api/assets/filter-options").json()
    assert options["years"] == [{"year": 2024, "count": 5}, {"year": 2009, "count": 1}]
    owners = {album["name"]: album["owner"] for album in options["albums"]}
    assert owners == {"Summer": None, "Trip": "Anna"}
