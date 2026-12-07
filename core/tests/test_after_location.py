# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a location saved or undone changes for the photos near it, at once (D-298): the hints of
the gallery and the comparisons of details, in a job of the core."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from conftest import FakeImmich, run_jobs, sync
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_details_runs import worker_on
from test_embeddings import encoded, run_module, start_worker
from test_similar_search import PARIS, QUERY, ROME, similar_to_query
from test_worker_api import db_call, lease

from steward import details, worker_queue
from steward.models import (
    Account,
    Asset,
    Embedding,
    Job,
    ModuleRun,
    PartnerAccess,
    SimilarHint,
)

Photos = dict[str, str]


@pytest.fixture
def photos(signed_in: TestClient, fake_immich: FakeImmich) -> Photos:
    """p.jpg and q.jpg alike, both without a location; far.jpg with one, little like them. Every
    photo has its vector, the hints are computed, and q.jpg was looked at by the details."""
    for hour, (name, exif) in enumerate({"p.jpg": {}, "q.jpg": {}, "far.jpg": PARIS}.items()):
        fake_immich.add_asset(
            taken=f"2024-05-01T{10 + hour}:00:00", originalFileName=name, exif=exif
        )
    sync(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    ids: Photos = {item["file_name"]: item["id"] for item in items}
    worker = start_worker(signed_in)
    vectors = {
        "p.jpg": QUERY,
        "q.jpg": similar_to_query(0.8, 1),
        "far.jpg": similar_to_query(0.1, 2),
    }
    for name, vector in vectors.items():
        assert run_module(signed_in, worker, ids[name], {"embedding": encoded(vector)}).is_success
    assert signed_in.post("/api/library/similar-hints").is_success
    run_jobs(signed_in)
    looked_at(signed_in, ids["q.jpg"])
    return ids


def looked_at(client: TestClient, asset_id: str) -> None:
    """The background pass looked at the photo and found nothing to compare it with."""

    async def work(db: Any) -> None:
        db.add(ModuleRun(asset_id=UUID(asset_id), module_id="details", status="done"))
        await db.commit()

    db_call(client, work)


def comparisons(client: TestClient) -> dict[str, tuple[int, str, list[str]]]:
    """File name -> (priority, status, files to compare with) of the comparisons queued."""

    async def work(db: Any) -> dict[str, tuple[int, str, list[str]]]:
        names = dict((await db.execute(select(Asset.id, Asset.original_file_name))).all())
        rows = await db.execute(
            select(ModuleRun.asset_id, Job)
            .join(Job, Job.id == ModuleRun.job_id)
            .where(ModuleRun.module_id == "details")
        )
        return {
            names[asset_id]: (
                job.priority,
                job.status,
                [names[UUID(other)] for other in worker_queue.others_of(job)],
            )
            for asset_id, job in rows
        }

    result: dict[str, tuple[int, str, list[str]]] = db_call(client, work)
    return result


def hint_names(client: TestClient, asset_id: str) -> list[str] | None:
    """The files the gallery hint of the photo names, most similar first."""

    async def work(db: Any) -> list[str] | None:
        hint = await db.get(SimilarHint, UUID(asset_id))
        if hint is None:
            return None
        names = dict((await db.execute(select(Asset.id, Asset.original_file_name))).all())
        return [names[other] for other in hint.neighbor_ids or []]

    result: list[str] | None = db_call(client, work)
    return result


def waiting_jobs(client: TestClient) -> list[list[str]]:
    """The photos of the looks after a location still waiting."""

    async def work(db: Any) -> list[list[str]]:
        found = await db.scalars(
            select(Job).where(Job.kind == details.AFTER_LOCATION, Job.status == "queued")
        )
        return [job.payload["asset_ids"] for job in found]

    result: list[list[str]] = db_call(client, work)
    return result


def locate(client: TestClient, asset_id: str) -> None:
    assert client.put(f"/api/assets/{asset_id}/location", json=ROME).is_success


def test_the_request_only_queues_the_look(signed_in: TestClient, photos: Photos) -> None:
    locate(signed_in, photos["p.jpg"])

    assert waiting_jobs(signed_in) == [[photos["p.jpg"]]]
    assert comparisons(signed_in) == {}


def test_a_photo_like_one_just_located_is_compared_with_it_ahead_of_the_background(
    signed_in: TestClient, photos: Photos
) -> None:
    assert hint_names(signed_in, photos["q.jpg"]) == ["far.jpg"]

    locate(signed_in, photos["p.jpg"])
    run_jobs(signed_in)

    assert comparisons(signed_in) == {
        "q.jpg": (worker_queue.PRIORITY_NEW, "queued", ["p.jpg", "far.jpg"])
    }
    # The gallery knows at once, not after the daily pass.
    assert hint_names(signed_in, photos["q.jpg"]) == ["p.jpg", "far.jpg"]


def test_a_comparison_waiting_in_the_queue_takes_the_photo_just_located(
    signed_in: TestClient, photos: Photos
) -> None:
    async def queue(db: Any) -> None:
        asset = await db.get(Asset, UUID(photos["q.jpg"]))
        await worker_queue.enqueue_pairs(db, asset, "details", [UUID(photos["far.jpg"])])

    db_call(signed_in, queue)

    locate(signed_in, photos["p.jpg"])
    run_jobs(signed_in)

    assert comparisons(signed_in) == {
        "q.jpg": (worker_queue.PRIORITY_NEW, "queued", ["p.jpg", "far.jpg"])
    }


def test_a_comparison_under_way_is_left_as_it_is(signed_in: TestClient, photos: Photos) -> None:
    async def queue(db: Any) -> None:
        asset = await db.get(Asset, UUID(photos["q.jpg"]))
        await worker_queue.enqueue_pairs(db, asset, "details", [UUID(photos["far.jpg"])])

    db_call(signed_in, queue)
    worker = worker_on(signed_in, "cuda")
    assert lease(signed_in, worker, ["details"]).status_code == 200

    locate(signed_in, photos["p.jpg"])
    run_jobs(signed_in)

    assert comparisons(signed_in) == {"q.jpg": (0, "running", ["far.jpg"])}


def test_without_automatic_comparisons_only_the_hints_change(
    signed_in: TestClient, photos: Photos
) -> None:
    signed_in.app.state.settings.auto_modules = "geoclip,similar"  # type: ignore[attr-defined]

    locate(signed_in, photos["p.jpg"])
    run_jobs(signed_in)

    assert comparisons(signed_in) == {}
    assert hint_names(signed_in, photos["q.jpg"]) == ["p.jpg", "far.jpg"]


def test_an_undone_location_is_forgotten_by_the_hints(
    signed_in: TestClient, photos: Photos
) -> None:
    locate(signed_in, photos["p.jpg"])
    run_jobs(signed_in)

    assert signed_in.post(f"/api/assets/{photos['p.jpg']}/location/undo").is_success
    run_jobs(signed_in)

    assert hint_names(signed_in, photos["q.jpg"]) == ["far.jpg"]
    # Without a location again, the photo has its own hint anew.
    assert hint_names(signed_in, photos["p.jpg"]) == ["far.jpg"]


def test_locations_saved_one_after_the_other_wait_in_one_job(
    signed_in: TestClient, photos: Photos
) -> None:
    locate(signed_in, photos["p.jpg"])
    body = {"ids": [photos["q.jpg"]], **ROME}
    assert signed_in.post("/api/selection/location", json=body).is_success

    assert waiting_jobs(signed_in) == [[photos["p.jpg"], photos["q.jpg"]]]


def test_a_long_list_goes_on_in_the_next_job(
    signed_in: TestClient, photos: Photos, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(details, "AFTER_LOCATION_S", -1.0)
    locate(signed_in, photos["p.jpg"])

    runner = signed_in.app.state.job_runner  # type: ignore[attr-defined]
    assert signed_in.portal.call(runner.run_once)  # type: ignore[union-attr]

    assert waiting_jobs(signed_in) == [[photos["p.jpg"]]]


def test_the_processing_page_tells_what_the_looks_did(
    signed_in: TestClient, photos: Photos
) -> None:
    assert signed_in.get("/api/library/workers").json()["after_location"] is None

    locate(signed_in, photos["p.jpg"])
    run_jobs(signed_in)

    summary = signed_in.get("/api/library/workers").json()["after_location"]
    assert (summary["neighbors"], summary["queued"]) == (1, 1)
    assert summary["at"]


def test_a_partners_photo_like_one_just_located_is_looked_at_too(
    signed_in: TestClient, photos: Photos, fake_immich: FakeImmich
) -> None:
    async def partner_photo(db: Any) -> str:
        """A photo without a location of an account that takes the signed-in one's photos."""
        mine = await db.scalar(select(Account))
        theirs = Account(
            immich_user_id=uuid4(), name="Alex", email="alex@example.com", api_key_encrypted="x"
        )
        db.add(theirs)
        await db.flush()
        db.add(PartnerAccess(account_id=theirs.id, partner_id=mine.id))
        source = await db.get(Asset, UUID(photos["q.jpg"]))
        asset = Asset(
            account_id=theirs.id,
            immich_id=uuid4(),
            type="IMAGE",
            visibility="timeline",
            original_file_name="theirs.jpg",
            file_created_at=source.file_created_at,
            local_taken_at=source.local_taken_at,
            immich_updated_at=source.immich_updated_at,
            synced_at=source.synced_at,
        )
        db.add(asset)
        await db.flush()
        run = ModuleRun(asset_id=asset.id, module_id="similar", status="done")
        db.add(run)
        await db.flush()
        db.add(
            Embedding(
                run_id=run.id,
                asset_id=asset.id,
                account_id=theirs.id,
                module_id="similar",
                module_version="1",
                region=False,
                located=False,
                vector=similar_to_query(0.7, 3),
            )
        )
        db.add(ModuleRun(asset_id=asset.id, module_id="details", status="done"))
        await db.commit()
        return str(asset.id)

    theirs = db_call(signed_in, partner_photo)

    locate(signed_in, photos["p.jpg"])
    run_jobs(signed_in)

    # Of the account's photos, it takes those of the timeline, as the card shows them.
    assert comparisons(signed_in)["theirs.jpg"][2] == ["p.jpg", "far.jpg"]
    assert hint_names(signed_in, theirs) == ["p.jpg", "far.jpg"]


# --- The list of a comparison waiting in the queue ---


def test_a_comparison_asked_again_puts_the_new_list_first(
    signed_in: TestClient, photos: Photos
) -> None:
    p, q, far = (UUID(photos[name]) for name in ("p.jpg", "q.jpg", "far.jpg"))

    async def work(db: Any) -> list[str]:
        asset = await db.get(Asset, q)
        await worker_queue.enqueue_pairs(db, asset, "details", [far, p])
        # Fewer photos (by hand): the list keeps its length, the new one first.
        run = await worker_queue.enqueue_pairs(db, asset, "details", [p])
        job = await db.get(Job, run.job_id)
        return worker_queue.others_of(job)

    assert db_call(signed_in, work) == [str(p), str(far)]


# --- The scheduler ---


def test_a_failing_scheduled_step_does_not_stop_the_others(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = signed_in.app.state.job_runner  # type: ignore[attr-defined]
    ran: list[str] = []

    async def failing() -> None:
        ran.append("modules")
        raise RuntimeError("boom")

    async def noted(name: str) -> None:
        ran.append(name)

    for name in (
        "schedule_syncs",
        "schedule_similar_hints",
        "schedule_view_groups",
        "forget_old_workers",
        "check_updates",
        "remask",
        "back_up",
        "close_idle_locked",
    ):
        monkeypatch.setattr(runner, name, lambda name=name: noted(name))
    monkeypatch.setattr(runner, "schedule_modules", failing)

    signed_in.portal.call(runner.schedule)  # type: ignore[union-attr]

    assert ran == [
        "schedule_syncs",
        "modules",
        "schedule_similar_hints",
        "schedule_view_groups",
        "forget_old_workers",
        "check_updates",
        "remask",
        "back_up",
        "close_idle_locked",
    ]
