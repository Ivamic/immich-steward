# SPDX-License-Identifier: AGPL-3.0-or-later
"""Matching details: which photos a photo is compared with (D-225).

"Similar photos" finds the photos that look like the photo; the `details` module of a worker then
compares the photo with the most similar of them point by point. The answers are kept per pair
(`DetailMatch`) and confirm the suggestions when they are shown (`modules.similar.candidates`).
"""

import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, bindparam, delete, exists, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from steward import account_settings, masks, partners, worker_queue
from steward.config import Settings
from steward.models import (
    EMBEDDING_DIM,
    Asset,
    AssetObjects,
    DetailMatch,
    Embedding,
    Job,
    ModuleRun,
    SimilarHint,
)
from steward.modules import similar

log = logging.getLogger(__name__)

MODULE_ID = "details"
OBJECTS_MODULE = "objects"
# Background comparisons waiting in the queue at most, and queued in one pass (each needs a search
# of the similar photos). A pass queues twice what the workers took since the last one, within
# these bounds: a worker with a GPU and the cache takes a hundred a minute and more (0.15.2), a
# slower one gets no more than it can take. A pass stops after AUTO_PASS_S, whatever is left.
AUTO_QUEUE_SIZE = 1000
AUTO_BATCH = 50
AUTO_BATCH_MAX = 500
AUTO_PASS_S = 20.0
# A photo not confirmed is looked at again this long after its last comparison: photos that got
# a location since may be similar to it now.
RECHECK_EVERY = timedelta(days=1)


async def targets(
    db: AsyncSession, run: ModuleRun, account_id: UUID, settings: Settings, limit: int
) -> list[UUID]:
    """The photos to compare the photo of a similar-photos run with: of its `limit` most similar
    photos with a location, those it was not compared with yet; most similar first."""
    found = await similar.neighbors(db, run, account_id, settings.similar_include_estimated)
    nearest = [n.asset_id for n in found[:limit]]
    compared = await similar.detail_inliers(db, run.asset_id, nearest)
    return [asset_id for asset_id in nearest if asset_id not in compared]


async def enqueue(
    db: AsyncSession,
    asset: Asset,
    settings: Settings,
    limit: int,
    priority: int = worker_queue.PRIORITY_BACKGROUND,
) -> ModuleRun | None:
    """Queues the comparison of the photo with its most similar photos; None when there is
    nothing to compare it with (no vector of the photo yet, no similar photos with a location,
    or all of them compared already)."""
    run = (await worker_queue.latest_runs(db, asset.id)).get(similar.MODULE_ID)
    if run is None or run.status != "done":
        return None
    others = await targets(db, run, asset.account_id, settings, limit)
    if not others:
        return None
    return await worker_queue.enqueue_pairs(db, asset, MODULE_ID, others, priority)


async def again(db: AsyncSession, asset: Asset, settings: Settings, limit: int) -> ModuleRun | None:
    """Forgets what the photo was compared with and compares it again with its most similar
    photos, ahead of the background (to see the masks of the settings now at work)."""
    await db.execute(
        delete(DetailMatch).where(
            or_(DetailMatch.asset_id == asset.id, DetailMatch.other_id == asset.id)
        )
    )
    await db.commit()
    run = await enqueue(db, asset, settings, limit, worker_queue.PRIORITY_USER)
    if run is not None and run.job_id is not None:
        # The masks of the pairs are shown from what the module `objects` found: the photos it
        # has not looked at yet go ahead of the background too (D-248).
        job = await db.get(Job, run.job_id)
        named = [UUID(other) for other in worker_queue.others_of(job)] if job else []
        looked_at = set(
            await db.scalars(
                select(AssetObjects.asset_id).where(AssetObjects.asset_id.in_([asset.id, *named]))
            )
        )
        for photo_id in [asset.id, *named]:
            photo = await db.get(Asset, photo_id)
            if photo is not None and photo_id not in looked_at:
                await worker_queue.enqueue_module(
                    db, photo, OBJECTS_MODULE, worker_queue.PRIORITY_USER
                )
    return run


def _runs_of(account_id: UUID) -> Any:
    return and_(
        ModuleRun.module_id == MODULE_ID,
        ModuleRun.status.not_in(worker_queue.ACTIVE),
        ModuleRun.asset_id.in_(select(Asset.id).where(Asset.account_id == account_id)),
    )


async def reset_count(db: AsyncSession, account_id: UUID) -> int:
    """How many photos of the account were compared (or looked at) by the module."""
    count = await db.scalar(
        select(func.count(func.distinct(ModuleRun.asset_id))).where(_runs_of(account_id))
    )
    return int(count or 0)


async def reset(db: AsyncSession, account_id: UUID) -> int:
    """Forgets every comparison of the account: the module compares the photos again by itself
    (on a worker with a GPU), with the masks of the settings now. Comparisons under way finish."""
    photos = await reset_count(db, account_id)
    mine = select(Asset.id).where(Asset.account_id == account_id)
    await db.execute(
        delete(DetailMatch).where(
            or_(DetailMatch.asset_id.in_(mine), DetailMatch.other_id.in_(mine))
        )
    )
    await db.execute(delete(ModuleRun).where(_runs_of(account_id)))
    await db.commit()
    return photos


async def rerun_failed(
    db: AsyncSession, account_id: UUID, settings: Settings, code: str | None
) -> int:
    """Queues again the comparisons of the account's photos whose latest one failed, each with
    the photos it is to be compared with now. A photo with nothing left to compare with (its
    similar photos compared already, by another run or from the other photo) is noted as looked
    at now, as the background pass does: it no longer counts as failed."""
    assets = list(
        await db.scalars(
            select(Asset)
            .where(Asset.account_id == account_id, worker_queue.latest_run_failed(MODULE_ID, code))
            .order_by(Asset.local_taken_at.desc())
        )
    )
    personal = await account_settings.get_all(db, account_id)
    count = 0
    for asset in assets:
        if await enqueue(db, asset, settings, personal["details_candidates_auto"]) is not None:
            count += 1
            continue
        db.add(
            ModuleRun(
                asset_id=asset.id,
                module_id=MODULE_ID,
                status="done",
                finished_at=datetime.now(UTC),
            )
        )
        await db.commit()
    return count


# What the last pass left in the queue, to see how fast the workers take it (one core process).
_pace: dict[str, int | None] = {"left": None}


def pass_size(queued: int, left: int | None) -> int:
    """How many to queue now: twice what the workers took since the last pass (`left` then,
    `queued` now), at least AUTO_BATCH and at most AUTO_BATCH_MAX, within AUTO_QUEUE_SIZE."""
    taken = max(0, left - queued) if left is not None else 0
    return min(AUTO_QUEUE_SIZE - queued, max(AUTO_BATCH, min(AUTO_BATCH_MAX, 2 * taken)))


async def auto_enqueue(db: AsyncSession, settings: Settings) -> int:
    """Tops up the background queue (`pass_size`) with, in this order: photos without a location
    that have their similar photos found and were never compared, newest first; comparisons made
    with other masks than their accounts' now (`masks.requeue`, D-273); photos compared more
    than `RECHECK_EVERY` ago and not confirmed, the longest ago first. Returns how many photos
    were queued.

    The second look is for what changed since: photos that got a location and are now similar to
    the photo, and the rest of the most similar ones after a comparison started by hand, which
    takes fewer. A photo with nothing left to compare with is noted as looked at now (an empty
    finished run when it has none), so that it is not looked at again at every pass.
    """
    queued = await db.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.kind == worker_queue.MODULE_JOB,
            Job.module_id == MODULE_ID,
            Job.status == "queued",
            Job.priority == worker_queue.PRIORITY_BACKGROUND,
        )
    )
    queued = queued or 0
    room = pass_size(queued, _pace["left"])
    _pace["left"] = queued
    if room <= 0:
        return 0
    started = time.monotonic()

    def has_run(module_id: str, *conditions: Any) -> Any:
        return exists().where(
            ModuleRun.asset_id == Asset.id,
            ModuleRun.module_id == module_id,
            worker_queue.whole_photo(),
            *conditions,
        )

    waiting = (
        Asset.latitude.is_(None),
        Asset.review_status == "new",
        Asset.visibility.in_(("timeline", "locked")),
        Asset.type.in_(worker_queue.asset_types(MODULE_ID)),
        Asset.is_trashed.is_(False),
        has_run(similar.MODULE_ID, ModuleRun.status == "done"),
    )
    personal: dict[UUID, dict[str, Any]] = {}
    # Every photo looked at, queued or not: the time of the pass is spent on all of them.
    looked = 0

    async def look_at(assets: list[Asset]) -> int:
        nonlocal looked
        count = 0
        for asset in assets:
            if time.monotonic() - started > AUTO_PASS_S:
                break  # the rest in the next pass: the database is shared with Immich
            looked += 1
            if asset.account_id not in personal:
                personal[asset.account_id] = await account_settings.get_all(db, asset.account_id)
            if await look(db, asset, settings, personal[asset.account_id]) is not None:
                count += 1
                continue
            # Nothing to do for it now: noted, so that it waits a day for the next look.
            now = datetime.now(UTC)
            latest = (await worker_queue.latest_runs(db, asset.id)).get(MODULE_ID)
            # A failed run stays as it was: the photo no longer counts as failed.
            if latest is None or latest.status == "failed":
                db.add(
                    ModuleRun(
                        asset_id=asset.id, module_id=MODULE_ID, status="done", finished_at=now
                    )
                )
            else:
                latest.finished_at = now
            await db.commit()
        return count

    never = list(
        await db.scalars(
            select(Asset)
            .where(*waiting, ~has_run(MODULE_ID))
            .order_by(Asset.local_taken_at.desc())
            .limit(room)
        )
    )
    new = await look_at(never)
    remasked = 0
    if new < room and time.monotonic() - started <= AUTO_PASS_S:
        remasked = await masks.requeue(db, room - new)
    again = 0
    if new + remasked < room and time.monotonic() - started <= AUTO_PASS_S:
        cutoff = datetime.now(UTC) - RECHECK_EVERY
        # Looked at last: the latest run of the module, finished or (for one that never
        # finished) made.
        looked_at = (
            select(func.max(func.coalesce(ModuleRun.finished_at, ModuleRun.created_at)))
            .where(
                ModuleRun.asset_id == Asset.id,
                ModuleRun.module_id == MODULE_ID,
                worker_queue.whole_photo(),
            )
            .correlate(Asset)
            .scalar_subquery()
        )
        again = await look_at(
            list(
                await db.scalars(
                    select(Asset)
                    .where(
                        *waiting,
                        ~has_run(MODULE_ID, ModuleRun.status.in_(worker_queue.ACTIVE)),
                        looked_at < cutoff,
                    )
                    .order_by(looked_at)
                    .limit(room - new - remasked)
                )
            )
        )
    count = new + remasked + again
    _pace["left"] = queued + count
    if count or looked:
        log.info(
            "details: looked at %d photos and queued %d in %.1f s (%d new, %d for the masks, "
            "%d looked at again; %d were in the queue, room for %d)",
            looked,
            count,
            time.monotonic() - started,
            new,
            remasked,
            again,
            queued,
            room,
        )
    return count


# A location just saved: for this many of the photos at most, the photos without a location most
# like each of them (this many) are looked at again at once, not a day later (`look_again_near`).
NEAR_LOOK_PHOTOS = 50
NEAR_LOOK_NEIGHBORS = 30

_QUERY = f"CAST(:query AS halfvec({EMBEDDING_DIM}))"
_UNLOCATED_NEAR = text(
    f"""
    SELECT near.asset_id FROM (
        SELECT asset_id, vector FROM embedding
        WHERE NOT region AND NOT located AND account_id = :account_id AND module_id = :module_id
            AND asset_id <> :asset_id
        ORDER BY binary_quantize(vector)::bit({EMBEDDING_DIM}) <~> binary_quantize({_QUERY})
        LIMIT :pool
    ) AS near
    ORDER BY near.vector <#> {_QUERY}
    LIMIT :limit
    """
).bindparams(bindparam("query", type_=Embedding.vector.type))


async def look_again_near(db: AsyncSession, settings: Settings, located: list[Asset]) -> int:
    """Photos just given a location may be what the photos without one that look like them were
    waiting for: their comparison is queued now, as the daily second look would do a day later.
    `enqueue` keeps only the photos for which there is something new to compare with. Only when
    the comparison runs by itself (`details` in STEWARD_AUTO_MODULES). Returns how many were
    queued."""
    if MODULE_ID not in settings.auto_module_ids:
        return 0
    seen: set[UUID] = {asset.id for asset in located}
    personal: dict[UUID, dict[str, Any]] = {}
    count = 0
    for photo in located[:NEAR_LOOK_PHOTOS]:
        vector = await db.scalar(
            select(Embedding.vector).where(
                Embedding.asset_id == photo.id,
                Embedding.module_id == similar.MODULE_ID,
                Embedding.region.is_(False),
            )
        )
        if vector is None:
            continue
        await db.execute(text(f"SET LOCAL hnsw.ef_search = {similar.POOL}"))
        await db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
        near = await db.scalars(
            _UNLOCATED_NEAR,
            {
                "query": vector,
                "account_id": photo.account_id,
                "module_id": similar.MODULE_ID,
                "asset_id": photo.id,
                "pool": similar.POOL,
                "limit": NEAR_LOOK_NEIGHBORS,
            },
        )
        for other_id in list(near):
            if other_id in seen:
                continue
            seen.add(other_id)
            asset = await db.get(Asset, other_id)
            if asset is None or not _waits(asset):
                continue
            latest = (await worker_queue.latest_runs(db, asset.id)).get(MODULE_ID)
            if latest is not None and latest.status in worker_queue.ACTIVE:
                continue
            if asset.account_id not in personal:
                personal[asset.account_id] = await account_settings.get_all(db, asset.account_id)
            if await look(db, asset, settings, personal[asset.account_id], search=True):
                count += 1
    await db.commit()
    return count


async def after_location(db: AsyncSession, settings: Settings, located: list[Asset]) -> None:
    """`look_again_near` after a location was saved; a failure here leaves the saved location
    alone (the daily second look still comes)."""
    try:
        await look_again_near(db, settings, located)
    except Exception:
        await db.rollback()
        log.exception("Could not queue the comparisons of the photos like the ones just located")


def _waits(asset: Asset) -> bool:
    """A photo the comparison runs for by itself (as `auto_enqueue` picks them)."""
    return (
        asset.latitude is None
        and asset.review_status == "new"
        and asset.visibility in ("timeline", "locked")
        and asset.type in worker_queue.asset_types(MODULE_ID)
        and not asset.is_trashed
    )


async def similar_to(
    db: AsyncSession,
    asset: Asset,
    run: ModuleRun,
    settings: Settings,
    since: datetime | None,
) -> list[UUID]:
    """The photos with a location most similar to the photo, most similar first: those its hint
    found (`similar_hints`), when the hint is newer than the photo's vector and than `since`;
    otherwise searched now. The hint costs a fraction of a millisecond, the search some 15 ms
    and the vector to and fro (measured on a library of 100 000 photos, 2026-12-05, D-268)."""
    hint = await db.get(SimilarHint, asset.id)
    if hint is not None and hint.neighbor_ids is not None:
        vector_at = await db.scalar(select(Embedding.created_at).where(Embedding.run_id == run.id))
        if vector_at is not None and hint.computed_at >= max(vector_at, since or vector_at):
            # What lost its location or went since is left out, and so is a partner's photo the
            # account may no longer take (left out in Settings, archived, ...: D-269); the rest
            # keeps its order.
            still = set(
                await db.scalars(
                    select(Asset.id).where(
                        Asset.id.in_(hint.neighbor_ids),
                        Asset.latitude.is_not(None),
                        partners.readable(asset.account_id),
                    )
                )
            )
            return [other for other in hint.neighbor_ids if other in still]
    found = await similar.neighbors(db, run, asset.account_id, settings.similar_include_estimated)
    return [n.asset_id for n in found]


async def look(
    db: AsyncSession,
    asset: Asset,
    settings: Settings,
    personal: dict[str, Any],
    search: bool = False,
) -> ModuleRun | None:
    """Queues the background comparison of the photo with those of its most similar photos it
    was not compared with yet; None when one of them shares enough details with it already
    (comparing it with more would change nothing) or there is nothing to compare it with.
    One look at the similar photos for both, from the hint where it will do (`similar_to`,
    D-268): a pass looks at hundreds a minute. `search`: search them now (a location was just
    saved: the hint does not know it yet)."""
    latest = await worker_queue.latest_runs(db, asset.id)
    run = latest.get(similar.MODULE_ID)
    if run is None or run.status != "done":
        return None
    # A second look is for the photos that got a location since the first: a hint older than
    # the first knows none of them.
    before = latest.get(MODULE_ID)
    since = (
        datetime.now(UTC)
        if search
        else (before.finished_at or before.created_at)
        if before is not None
        else None
    )
    found = await similar_to(db, asset, run, settings, since)
    shared = await similar.detail_inliers(db, asset.id, found)
    if any(masks.is_confirmed(pair, personal) for pair in shared.values()):
        return None
    limit = personal["details_candidates_auto"]
    others = [other for other in found[:limit] if other not in shared]
    if not others:
        return None
    return await worker_queue.enqueue_pairs(
        db, asset, MODULE_ID, others, worker_queue.PRIORITY_BACKGROUND
    )
