# SPDX-License-Identifier: AGPL-3.0-or-later
"""Masks of people and animals before matching details (D-248, D-256)."""

from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from test_details_confirm import places
from test_details_runs import worker_on
from test_similar_search import library, similar  # noqa: F401
from test_worker_api import db_call

from steward import details, masks, worker_queue
from steward.models import Asset, AssetObjects, DetailMatch, Job, ModuleRun

Library = dict[str, str]
PERSON_KEY = "person+animal:6"


def compared(
    client: TestClient,
    photo: str,
    other: str,
    inliers: int,
    masked: bool | None = None,
    key: str | None = None,
) -> None:
    async def work(db: Any) -> None:
        db.add(
            DetailMatch(
                asset_id=UUID(photo),
                other_id=UUID(other),
                matches=inliers * 2,
                inliers=inliers,
                lines=[],
                module_version="1",
                masked=masked,
                mask_key=key,
            )
        )
        await db.commit()

    db_call(client, work)


def found(client: TestClient, photo: str, groups: dict[str, Any]) -> None:
    """The answer of the module `objects` for the photo."""

    async def work(db: Any) -> None:
        run = ModuleRun(asset_id=UUID(photo), module_id="objects", status="done")
        db.add(run)
        await db.flush()
        db.add(
            AssetObjects(
                asset_id=UUID(photo),
                run_id=run.id,
                groups=groups,
                found=[],
                labels=b"png",
                module_version="1",
            )
        )
        await db.commit()

    db_call(client, work)


def pair(client: TestClient, photo: str, other: str) -> DetailMatch:
    async def work(db: Any) -> DetailMatch:
        row = await db.get(DetailMatch, (UUID(photo), UUID(other)))
        assert row is not None
        return row  # type: ignore[no-any-return]

    result: DetailMatch = db_call(client, work)
    return result


def alpha(image: Any, at: tuple[int, int]) -> int:
    value = image.getpixel(at)
    assert isinstance(value, tuple)
    return int(value[3])


def requeue(client: TestClient, room: int = 50) -> int:
    async def work(db: Any) -> int:
        return await masks.requeue(db, room)

    result: int = db_call(client, work)
    return result


def queued_others(client: TestClient, photo: str) -> list[str]:
    async def work(db: Any) -> list[str]:
        job = await db.scalar(
            select(Job)
            .join(ModuleRun, ModuleRun.job_id == Job.id)
            .where(ModuleRun.asset_id == UUID(photo), ModuleRun.module_id == "details")
        )
        return worker_queue.others_of(job) if job else []

    result: list[str] = db_call(client, work)
    return result


def lease(client: TestClient, worker: dict[str, str]) -> Any:
    return client.post("/api/worker/lease", json={"modules": ["details"]}, headers=worker)


def ask(client: TestClient, library: Library, others: list[str]) -> None:  # noqa: F811
    """A comparison of the query photo started by hand."""

    async def work(db: Any) -> None:
        asset = await db.get(Asset, UUID(library["query.jpg"]))
        await worker_queue.enqueue_pairs(
            db, asset, "details", [UUID(library[o]) for o in others], worker_queue.PRIORITY_USER
        )

    db_call(client, work)


def test_a_worker_before_0_15_compares_nothing_while_masks_are_on(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    ask(signed_in, library, ["kotor.jpg"])
    old = worker_on(signed_in, "cuda", name="old")
    signed_in.post(
        "/api/worker/register",
        json={
            "name": "old",
            "modules": ["details"],
            "device": "cuda",
            "version": "0.14.0",
            "protocol_version": 1,
        },
        headers={"Authorization": old["Authorization"]},
    )
    assert lease(signed_in, old).status_code == 204
    # With the masks off, it does.
    assert signed_in.put("/api/settings", json={"masks_enabled": False}).is_success
    job = lease(signed_in, old)
    assert job.status_code == 200
    assert job.json()["masks"] is None


def test_the_job_names_the_masks_and_the_answer_keeps_them(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    ask(signed_in, library, ["kotor.jpg", "budva.jpg"])
    worker = worker_on(signed_in, "cuda")
    job = lease(signed_in, worker).json()
    assert job["masks"] == {"groups": ["person", "animal"], "grow": 6}
    body = {
        "module_version": "1",
        "candidates": [],
        "pairs": [
            {"other": library["kotor.jpg"], "matches": 100, "inliers": 85, "masked": True},
            {"other": library["budva.jpg"], "matches": 50, "inliers": 20, "masked": False},
        ],
    }
    done = signed_in.post(f"/api/worker/jobs/{job['job_id']}/result", json=body, headers=worker)
    assert done.status_code == 204
    kotor = pair(signed_in, library["query.jpg"], library["kotor.jpg"])
    assert (kotor.masked, kotor.mask_key) == (True, PERSON_KEY)
    budva = pair(signed_in, library["query.jpg"], library["budva.jpg"])
    assert (budva.masked, budva.mask_key) == (False, PERSON_KEY)


def test_a_masked_pair_confirms_from_80_points(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    # 85 points: not enough without masks (100), enough with them (80).
    compared(signed_in, library["query.jpg"], library["budva.jpg"], 85, masked=False)
    assert ("budva.jpg", "confident", True) not in places(similar(signed_in, library["query.jpg"]))

    async def mask(db: Any) -> None:
        row = await db.get(DetailMatch, (UUID(library["query.jpg"]), UUID(library["budva.jpg"])))
        row.masked = True
        await db.commit()

    db_call(signed_in, mask)
    assert places(similar(signed_in, library["query.jpg"]))[0] == ("budva.jpg", "confident", True)
    items = signed_in.get(
        "/api/assets", params={"month": "2024-05", "details_confirmed": True}
    ).json()
    assert [item["file_name"] for item in items] == ["query.jpg"]
    # The threshold is a personal setting.
    assert signed_in.put("/api/settings", json={"details_masked_from": 90}).is_success
    assert places(similar(signed_in, library["query.jpg"]))[0][2] is False


def test_pairs_compared_before_masks_are_brought_to_them(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    query, kotor, budva = library["query.jpg"], library["kotor.jpg"], library["budva.jpg"]
    near, paris = library["kotor-near.jpg"], library["paris.jpg"]
    compared(signed_in, query, kotor, 150)  # before 0.15: no key
    compared(signed_in, query, budva, 120)
    compared(signed_in, query, near, 90)
    compared(signed_in, query, paris, 30)
    # Kotor shows a person; Budva nothing; the other photo of Kotor is not looked at yet.
    found(signed_in, query, {})
    found(signed_in, kotor, {"person": {"count": 1, "cover": 0.2}})
    found(signed_in, budva, {"vehicle": {"count": 2, "cover": 0.1}})
    assert signed_in.get("/api/settings/masks").json() == {"pending": 3}

    assert requeue(signed_in) == 1
    # Too few points to be confirmed either way: the key, at once, whatever the photos show.
    assert pair(signed_in, query, paris).mask_key == PERSON_KEY
    # Nothing of the groups in either photo: the same answer, only the key.
    assert pair(signed_in, query, budva).mask_key == PERSON_KEY
    # A person in one of them: compared again; waiting for `objects`: left as it is.
    assert queued_others(signed_in, query) == [kotor]
    assert pair(signed_in, query, kotor).mask_key is None
    assert pair(signed_in, query, near).mask_key is None
    assert signed_in.get("/api/settings/masks").json() == {"pending": 2}
    # Queued once.
    assert requeue(signed_in) == 0


def test_without_room_the_pairs_only_take_the_key(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    query, kotor, budva = library["query.jpg"], library["kotor.jpg"], library["budva.jpg"]
    compared(signed_in, query, kotor, 150)
    compared(signed_in, query, budva, 120)
    found(signed_in, query, {})
    found(signed_in, kotor, {"person": {"count": 1, "cover": 0.2}})
    found(signed_in, budva, {})

    # The minute pass of the masks, with no worker to give the room (D-273).
    assert requeue(signed_in, 0) == 0
    assert pair(signed_in, query, budva).mask_key == PERSON_KEY
    assert queued_others(signed_in, query) == []


def test_the_room_bounds_the_photos_queued_and_busy_ones_take_none_of_it(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    query, kotor, near = library["query.jpg"], library["kotor.jpg"], library["kotor-near.jpg"]
    compared(signed_in, query, kotor, 150)
    compared(signed_in, near, kotor, 120)
    found(signed_in, query, {})
    found(signed_in, near, {})
    found(signed_in, kotor, {"person": {"count": 1, "cover": 0.2}})

    # The most points first.
    assert requeue(signed_in, 1) == 1
    assert queued_others(signed_in, query) == [kotor]
    assert queued_others(signed_in, near) == []
    # The queued photo is not looked at again: the next one gets the room.
    assert requeue(signed_in, 1) == 1
    assert queued_others(signed_in, near) == [kotor]
    assert requeue(signed_in, 5) == 0


def test_the_background_pass_gives_its_room_to_the_masks(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    query, kotor = library["query.jpg"], library["kotor.jpg"]
    compared(signed_in, query, kotor, 150)
    found(signed_in, query, {})
    found(signed_in, kotor, {"person": {"count": 1, "cover": 0.2}})

    async def looked_at_now(db: Any) -> None:
        # Compared a moment ago with the masks of then: neither new nor due for a second look.
        db.add(ModuleRun(asset_id=UUID(query), module_id="details", status="done"))
        await db.commit()

    db_call(signed_in, looked_at_now)

    async def work(db: Any) -> int:
        return await details.auto_enqueue(db, signed_in.app.state.settings)  # type: ignore[attr-defined]

    assert db_call(signed_in, work) == 1
    assert kotor in queued_others(signed_in, query)


def test_masks_turned_off_compare_again_only_the_masked_pairs(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    query, kotor, budva = library["query.jpg"], library["kotor.jpg"], library["budva.jpg"]
    compared(signed_in, query, kotor, 90, masked=True, key=PERSON_KEY)
    compared(signed_in, query, budva, 30, masked=False, key=PERSON_KEY)
    assert signed_in.put("/api/settings", json={"masks_enabled": False}).is_success

    assert requeue(signed_in) == 1
    assert queued_others(signed_in, query) == [kotor]
    budva_pair = pair(signed_in, query, budva)
    assert (budva_pair.mask_key, budva_pair.masked) == ("off", None)


def test_a_photo_compared_again_forgets_its_comparisons(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    query = library["query.jpg"]
    compared(signed_in, query, library["kotor.jpg"], 150)
    compared(signed_in, library["budva.jpg"], query, 120)
    response = signed_in.post(f"/api/assets/{query}/details/again")
    assert response.status_code == 200

    async def left(db: Any) -> int:
        return len((await db.scalars(select(DetailMatch))).all())

    assert db_call(signed_in, left) == 0
    # Queued ahead of the background, with its most similar photos (5 by default).
    assert len(queued_others(signed_in, query)) == 5

    # And what is in them, for the masks of the pairs: the photo and the five, ahead too.
    async def objects_queued(db: Any) -> int:
        rows = await db.scalars(
            select(Job).where(
                Job.module_id == "objects", Job.priority == worker_queue.PRIORITY_USER
            )
        )
        return len(rows.all())

    assert db_call(signed_in, objects_queued) == 6


def test_every_comparison_can_be_forgotten(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    compared(signed_in, library["query.jpg"], library["kotor.jpg"], 150)

    async def ran(db: Any) -> None:
        db.add(ModuleRun(asset_id=UUID(library["query.jpg"]), module_id="details", status="done"))
        await db.commit()

    db_call(signed_in, ran)
    assert signed_in.get("/api/library/details/reset").json() == {"photos": 1}
    assert signed_in.post("/api/library/details/reset").json() == {"photos": 1}
    assert signed_in.get("/api/library/details/reset").json() == {"photos": 0}
    assert signed_in.get("/api/settings/masks").json() == {"pending": 0}


def test_little_background_and_the_mask_picture(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    import io

    from PIL import Image

    labels = io.BytesIO()
    Image.fromarray(__import__("numpy").array([[1, 2], [0, 3]], dtype="uint8")).save(
        labels, format="PNG"
    )

    async def store(db: Any, photo: str, groups: dict[str, Any]) -> None:
        run = ModuleRun(asset_id=UUID(photo), module_id="objects", status="done")
        db.add(run)
        await db.flush()
        db.add(
            AssetObjects(
                asset_id=UUID(photo),
                run_id=run.id,
                groups=groups,
                found=[],
                labels=labels.getvalue(),
                module_version="1",
            )
        )
        await db.commit()

    close_up = {"person": {"count": 1, "cover": 0.6}, "animal": {"count": 1, "cover": 0.2}}
    db_call(signed_in, lambda db: store(db, library["query.jpg"], close_up))
    db_call(
        signed_in,
        lambda db: store(
            db,
            library["kotor.jpg"],
            {"person": {"count": 1, "cover": 0.3}, "vehicle": {"count": 1, "cover": 0.1}},
        ),
    )

    detail = signed_in.get(f"/api/assets/{library['query.jpg']}").json()
    assert detail["little_background"] is True
    assert detail["objects"] == close_up
    assert signed_in.get(f"/api/assets/{library['kotor.jpg']}").json()["little_background"] is False
    items = signed_in.get(
        "/api/assets",
        params={"month": "2024-05", "show": ["todo", "with"], "little_background": True},
    ).json()
    assert [item["file_name"] for item in items] == ["query.jpg"]

    def found_with(**params: bool | str) -> list[str]:
        query = {"month": "2024-05", "show": ["todo", "with"]} | params
        return sorted(i["file_name"] for i in signed_in.get("/api/assets", params=query).json())

    assert found_with(people=True) == ["kotor.jpg", "query.jpg"]
    assert found_with(animals=True) == ["query.jpg"]
    assert found_with(people=True, animals=True) == ["query.jpg"]
    # "true" of older links is "only"; "without" leaves the marked photos out (D-289).
    assert found_with(people="only") == found_with(people=True)
    everything = set(found_with())
    assert set(found_with(people="without")) == everything - {"kotor.jpg", "query.jpg"}
    assert found_with(people="only", animals="without") == ["kotor.jpg"]
    assert found_with(vehicles="only") == ["kotor.jpg"]
    assert "kotor.jpg" not in found_with(vehicles="without")
    assert set(found_with(little_background="without")) == everything - {"query.jpg"}

    # The map takes what is in the photo too (D-289); query.jpg has no location.
    def on_the_map(**params: str) -> int:
        world: dict[str, int | str] = {
            "south": -90,
            "west": -180,
            "north": 90,
            "east": 180,
            "zoom": 3,
        }
        answer = signed_in.get("/api/assets/map/cells", params={**world, **params})
        return sum(cell["photos"] for cell in answer.json()["cells"])

    located = on_the_map()
    assert on_the_map(people="only") == 1
    assert on_the_map(vehicles="without") == located - 1
    assert on_the_map(animals="only") == 0
    assert (
        signed_in.get("/api/assets", params={"month": "2024-05", "people": "some"}).status_code
        == 422
    )
    # Without the animals 0.6 is not enough.
    assert signed_in.put("/api/settings", json={"masks_groups": ["person"]}).is_success
    assert signed_in.get(f"/api/assets/{library['query.jpg']}").json()["little_background"] is False

    picture = signed_in.get(f"/api/assets/{library['query.jpg']}/mask.png")
    assert picture.headers["content-type"] == "image/png"
    pixels = Image.open(io.BytesIO(picture.content))
    assert pixels.mode == "RGBA"
    assert alpha(pixels, (0, 0)) > 0  # the person
    assert alpha(pixels, (1, 0)) == 0  # the animal: not chosen now
    both = signed_in.get(
        f"/api/assets/{library['query.jpg']}/mask.png", params={"groups": ["person", "animal"]}
    )
    assert alpha(Image.open(io.BytesIO(both.content)), (1, 0)) > 0
    assert signed_in.get(f"/api/assets/{library['budva.jpg']}/mask.png").status_code == 404


def test_the_mask_picture_needs_no_numpy(monkeypatch: Any) -> None:
    """The core image has no NumPy (it came with the worker's packages in the tests only)."""
    import io
    import sys

    from PIL import Image

    labels = io.BytesIO()
    image = Image.new("L", (3, 1), 0)
    image.putpixel((0, 0), 1)
    image.putpixel((1, 0), 2)
    image.save(labels, format="PNG")
    monkeypatch.setitem(sys.modules, "numpy", None)
    out = Image.open(io.BytesIO(masks.picture(labels.getvalue(), ["person"])))
    assert alpha(out, (0, 0)) > 0
    assert alpha(out, (1, 0)) == 0
    assert alpha(out, (2, 0)) == 0
