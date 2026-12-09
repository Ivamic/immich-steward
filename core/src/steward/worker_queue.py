# SPDX-License-Identifier: AGPL-3.0-or-later
"""Jobs for workers: running a location module on one asset.

A worker leases a job for a while (`Settings.worker_lease_seconds`) and must report the result
or extend the lease before it ends. A job whose lease ran out goes back to the queue, so a worker
that disappears (laptop closed) delays the job but never loses it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, case, delete, exists, func, literal, or_, select, true
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql import ColumnElement

from steward import embeddings, schedule
from steward.errors import ApiError
from steward.models import (
    Account,
    Asset,
    AssetObjects,
    AssetOrientation,
    DetailMatch,
    Job,
    LockedFolder,
    ModulePause,
    ModuleRun,
    Worker,
)

MODULE_JOB = "module"
ACTIVE = ("queued", "running")

# Priorities: the user waits for a run started from the photo card; photos new in the library
# go before the rest of it.
PRIORITY_BACKGROUND = 0
PRIORITY_NEW = 10
PRIORITY_USER = 100

# Why a run failed (`ModuleRun.error_code`).
# The photo cannot be had from Immich: deleted, or Immich cannot make its preview.
IMAGE_UNAVAILABLE = "image_unavailable"
# Immich refused the API key of the photo's owner (revoked key, missing permission).
IMMICH_AUTH = "immich_auth"
# The worker got the photo but cannot read it.
IMAGE_INVALID = "image_invalid"
# The module failed on the photo.
MODULE_ERROR = "module_error"
# The worker failed to talk to the core about the job (e.g. the core refused its result).
WORKER_ERROR = "worker_error"
# The job never finished in time: its worker crashed, hung or went away, three times.
LEASE_EXPIRED = "lease_expired"
FAILURE_CODES = (
    IMAGE_UNAVAILABLE,
    IMMICH_AUTH,
    IMAGE_INVALID,
    MODULE_ERROR,
    WORKER_ERROR,
    LEASE_EXPIRED,
)

# Automatic runs keep at most this many background jobs per module queued: enough for the
# workers between two scheduler ticks (1 min), without queuing the whole library. A light module
# goes fast: orientation ran at ~6 photos/s on two workers (2026-11-22), and 500 left them idle
# for part of each minute. Every lease looks through the queue of its modules, so not much more.
# Runs started by hand have a higher priority and never wait behind them.
AUTO_QUEUE_SIZE = 2000

# Photos a sync found within this time count as new (`Asset.added_at`).
NEW_PHOTO_WINDOW = timedelta(days=2)

# A worker not seen for this long is forgotten; if it comes back, it registers anew.
FORGET_WORKER_AFTER = timedelta(days=30)

# `ModulePause.module_id` that pauses every module.
ALL_MODULES = "*"

# What a worker says it is doing (`Worker.state`). The model states are the slow ones: the first
# start downloads gigabytes, and loading a model on a CPU takes a minute or more.
IDLE = "idle"  # no jobs for it
BUSY = "busy"  # its computer is busy (`STEWARD_WORKER_MAX_LOAD`), it waits
DOWNLOADING = "downloading"  # downloading the weights of a model
LOADING = "loading"  # loading a model into memory
WORKING = "working"  # running a module on a photo
WORKER_STATES = (IDLE, BUSY, DOWNLOADING, LOADING, WORKING)
MODEL_STATES = (DOWNLOADING, LOADING)


@dataclass(frozen=True)
class Lease:
    job: Job
    run: ModuleRun


def whole_photo() -> ColumnElement[bool]:
    """Runs on the whole photo, as opposed to a part the user selected (FR-35).

    Only these count for the library: progress, failures, filters, automatic runs.
    """
    return ModuleRun.region.is_(None)


async def enqueue_module(
    db: AsyncSession,
    asset: Asset,
    module_id: str,
    priority: int = PRIORITY_BACKGROUND,
    region: dict[str, float] | None = None,
    turn: int = 0,
) -> ModuleRun:
    """Queues a module run unless one is already queued or running; raises its priority.

    A run on a part of the photo is separate from the runs on the whole photo; a part chosen
    anew replaces the part of a run still waiting in the queue.
    """
    active = await db.scalar(
        select(ModuleRun).where(
            ModuleRun.asset_id == asset.id,
            ModuleRun.module_id == module_id,
            ModuleRun.status.in_(ACTIVE),
            whole_photo() if region is None else ModuleRun.region.is_not(None),
        )
    )
    if active is not None and (region is None or active.status == "queued"):
        job = await db.get(Job, active.job_id) if active.job_id else None
        if job is not None and job.priority < priority:
            job.priority = priority
        active.region = region
        if active.status == "queued":
            active.turn = turn
        await db.commit()
        return active
    job = Job(
        kind=MODULE_JOB,
        account_id=asset.account_id,
        module_id=module_id,
        priority=priority,
        payload={"asset_id": str(asset.id)},
    )
    db.add(job)
    await db.flush()
    run = ModuleRun(
        asset_id=asset.id,
        module_id=module_id,
        job_id=job.id,
        status="queued",
        region=region,
        turn=turn,
    )
    db.add(run)
    await db.commit()
    return run


# Modules that compare the photo of a job with other photos instead of suggesting places for it.
# Modules that compare the photo with others the job names: photos of the library (`details`),
# street-level images handed over by the core (`street`, D-244).
PAIR_MODULES = ("details", "street")
STREET_MODULE = "street"
# The most street-level images one comparison takes (as many as the card shows).
STREET_OTHERS = 40
# The most answers kept for a photo, from all its comparisons together.
STREET_KEPT = 200
# Photos one job compares its photo with, at most: the most similar photos (`details`, as the
# settings allow) or a batch of the photos near a point (`steward.nearby`).
MAX_OTHERS = 50


async def enqueue_pairs(
    db: AsyncSession,
    asset: Asset,
    module_id: str,
    others: list[UUID],
    priority: int = PRIORITY_BACKGROUND,
) -> ModuleRun:
    """Queues a comparison of the photo with other photos of its account or of its partners.

    A comparison still waiting in the queue takes the new list first, then the photos its own
    named besides, as many as the longer of the two; one already running is left as it is.
    """
    run = await enqueue_module(db, asset, module_id, priority)
    job = await db.get(Job, run.job_id) if run.job_id else None
    if job is not None and job.status == "queued":
        names = list(dict.fromkeys(str(other) for other in others if other != asset.id))
        # A comparison asked again with fewer photos (by hand, after the one queued by itself)
        # keeps the length of its list; a photo that just got a location (`details.look_near`)
        # gets into a list waiting with the old ones.
        waiting = [str(other) for other in job.payload.get("others") or []]
        size = min(MAX_OTHERS, max(len(names), len(waiting)))
        job.payload = {**job.payload, "others": list(dict.fromkeys([*names, *waiting]))[:size]}
        await db.commit()
    return run


def has_gpu(worker: Worker) -> bool:
    return worker.device.startswith("cuda")


async def taken_by_gpu(
    db: AsyncSession,
    worker: Worker,
    within: timedelta,
    able: Callable[[Worker, str], bool] = lambda _worker, _module: True,
) -> frozenset[str]:
    """The pair modules whose jobs started by hand another worker with a GPU takes now: one
    connected (as on the Processing page), with the module on and within its hours (D-265).
    `able`: whether that worker can run the module at all (masks need a recent worker)."""
    if has_gpu(worker):
        return frozenset()
    zone, _ = schedule.server_zone()
    now = datetime.now(UTC)
    taken: set[str] = set()
    for other in await active_workers(db, within):
        if other.id == worker.id or not has_gpu(other):
            continue
        if not schedule.is_open(other.schedule, now.astimezone(zone)):
            continue
        for module in PAIR_MODULES:
            if (
                module in (other.modules or [])
                and module not in (other.disabled_modules or [])
                and able(other, module)
            ):
                taken.add(module)
    return frozenset(taken)


def others_of(job: Job) -> list[str]:
    """What the job compares its photo with: ids of photos, or street-level images
    ("mapillary:123")."""
    return [str(other) for other in job.payload.get("others") or []]


async def enqueue_street(db: AsyncSession, asset: Asset, images: list[str]) -> ModuleRun:
    """Queues a comparison of the photo with street-level images the user was shown; one still
    waiting takes the new list, one running is left as it is."""
    run = await enqueue_module(db, asset, STREET_MODULE, PRIORITY_USER)
    job = await db.get(Job, run.job_id) if run.job_id else None
    if job is not None and job.status == "queued":
        job.payload = {**job.payload, "others": list(dict.fromkeys(images))[:STREET_OTHERS]}
        await db.commit()
    return run


async def latest_runs(
    db: AsyncSession, asset_id: UUID, region: bool = False
) -> dict[str, ModuleRun]:
    """The newest run of every module for the asset: on the whole photo, or on a part of it."""
    runs = await db.scalars(
        select(ModuleRun)
        .where(
            ModuleRun.asset_id == asset_id,
            ModuleRun.region.is_not(None) if region else whole_photo(),
        )
        .order_by(ModuleRun.created_at.desc())
    )
    latest: dict[str, ModuleRun] = {}
    for run in runs:
        latest.setdefault(run.module_id, run)
    return latest


async def active_workers(db: AsyncSession, within: timedelta) -> list[Worker]:
    since = datetime.now(UTC) - within
    return list(
        await db.scalars(
            select(Worker)
            .where(Worker.online.is_(True), Worker.last_seen_at >= since)
            .order_by(Worker.name)
        )
    )


async def queue_position(db: AsyncSession, run: ModuleRun) -> int | None:
    """How many jobs of the module a worker takes before this queued run (None if not queued)."""
    if run.status != "queued" or run.job_id is None:
        return None
    job = await db.get(Job, run.job_id)
    if job is None:
        return None
    ahead = await db.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.kind == MODULE_JOB,
            Job.module_id == job.module_id,
            Job.status.in_(ACTIVE),
            or_(
                Job.priority > job.priority,
                and_(Job.priority == job.priority, Job.created_at < job.created_at),
            ),
        )
    )
    return int(ahead or 0)


async def forget_worker(db: AsyncSession, worker: Worker) -> None:
    """Removes a worker from the list; what it still held goes back to the queue."""
    jobs = await db.scalars(
        select(Job).where(Job.worker_id == worker.id, Job.status == "running").with_for_update()
    )
    for job in jobs:
        await _requeue_or_drop(db, job)
    await db.delete(worker)
    await db.commit()


async def forget_old_workers(db: AsyncSession) -> int:
    """Forgets the workers not seen for `FORGET_WORKER_AFTER`."""
    old = list(
        await db.scalars(
            select(Worker).where(Worker.last_seen_at < datetime.now(UTC) - FORGET_WORKER_AFTER)
        )
    )
    for worker in old:
        await forget_worker(db, worker)
    return len(old)


async def say_goodbye(db: AsyncSession, worker: Worker) -> None:
    """The worker stops: it is no longer counted as available, and a job it was running goes
    back to the queue at once (stopping is not a failure of the job)."""
    worker.online = False
    worker.state = worker.state_module = worker.state_since = None
    jobs = await db.scalars(
        select(Job).where(Job.worker_id == worker.id, Job.status == "running").with_for_update()
    )
    for job in jobs:
        await _requeue_or_drop(db, job)
    await db.commit()


async def give_back(db: AsyncSession, leased: Lease, error: str) -> None:
    """The job could not be done for a reason outside it (Immich is down): it goes back to the
    queue without using up an attempt."""
    _requeue(leased.job, leased.run, refund=True)
    leased.job.error = error
    await db.commit()


# Modules that need every photo, not only the ones without a location: the vectors of the photos
# with a location are what similar photos (M3) are searched among.
INDEXING_MODULES = ("similar",)
# Modules about the photo itself, not its place: they run on every photo alike (D-237).
WHOLE_LIBRARY_MODULES = ("orientation", "objects")
# Modules that run on videos too, by their preview (the cover frame Immich makes, 0.15): similar
# photos, whose videos with a location are samples like the photos (D-251), and the details
# (`steward.details`), and what is in them (`objects`, D-248). GeoCLIP and the orientation stay
# with the photos.
VIDEO_MODULES = ("similar", "details", "objects")


def asset_types(module_id: str) -> tuple[str, ...]:
    """The kinds of assets the module runs on automatically."""
    return ("IMAGE", "VIDEO") if module_id in VIDEO_MODULES else ("IMAGE",)


# Photos of the locked folder are processed too, but handed to workers only while it is open.
LOCKED = ("locked", "missing")


def waiting_for_pin() -> ColumnElement[bool]:
    """Module jobs of locked photos whose folder is closed: they wait in the queue."""
    return exists(
        select(literal(1))
        .select_from(ModuleRun)
        .join(Asset, Asset.id == ModuleRun.asset_id)
        .outerjoin(LockedFolder, LockedFolder.account_id == Asset.account_id)
        .where(
            ModuleRun.job_id == Job.id,
            Asset.visibility.in_(LOCKED),
            LockedFolder.opened_at.is_(None),
        )
    )


async def waiting_for_pin_count(db: AsyncSession, account: Account) -> int:
    count = await db.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.kind == MODULE_JOB,
            Job.account_id == account.id,
            Job.status == "queued",
            waiting_for_pin(),
        )
    )
    return count or 0


def _auto_eligible(module_id: str) -> tuple[ColumnElement[bool], ColumnElement[int]]:
    """Photos the module runs on automatically, and which of them go first (lower first)."""
    needs_location = and_(
        Asset.latitude.is_(None),
        Asset.review_status == "new",
        Asset.visibility.in_(("timeline", "locked")),
    )
    if module_id in WHOLE_LIBRARY_MODULES:
        return Asset.visibility.in_(("timeline", "archive", "locked")), literal(0)
    if module_id not in INDEXING_MODULES:
        return needs_location, literal(0)
    # The search index first, so that suggestions have something to be found among.
    located = and_(embeddings.located(), Asset.visibility.in_(("timeline", "archive", "locked")))
    return or_(located, needs_location), case((located, 0), else_=1)


async def auto_enqueue(db: AsyncSession, module_id: str) -> int:
    """Tops up the background queue of the module with photos that still need it.

    Photos without a location; for indexing modules also the photos with one, first. Videos too
    for the modules that read their preview (`VIDEO_MODULES`). Never twice: a photo that already
    has a run of the module (whatever its result) is not queued again automatically. Accounts
    take turns, newest photos first within each, so that every user sees progress on their own
    library.

    Photos new in the library are queued at once, whatever the size of the queue, and go before
    the rest of it: a photo taken today is not left behind hundreds of old ones.
    """
    if module_id == STREET_MODULE:
        # Only by hand from a card, with the images it shows: nothing to compare with otherwise.
        return 0
    new = Asset.added_at > datetime.now(UTC) - NEW_PHOTO_WINDOW
    count = await _enqueue_eligible(db, module_id, new, PRIORITY_NEW, AUTO_QUEUE_SIZE)
    queued = await db.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.kind == MODULE_JOB,
            Job.module_id == module_id,
            Job.status == "queued",
            Job.priority == PRIORITY_BACKGROUND,
        )
    )
    room = AUTO_QUEUE_SIZE - (queued or 0)
    if room > 0:
        count += await _enqueue_eligible(db, module_id, true(), PRIORITY_BACKGROUND, room)
    return count


async def _enqueue_eligible(
    db: AsyncSession, module_id: str, among: ColumnElement[bool], priority: int, limit: int
) -> int:
    """Queues up to `limit` photos the module still needs to run on automatically, of `among`."""
    eligible, group = _auto_eligible(module_id)
    # 1st newest photo of every account, then the 2nd of every account, and so on.
    turn = (
        func.row_number()
        .over(partition_by=(Asset.account_id, group), order_by=Asset.local_taken_at.desc())
        .label("turn")
    )
    candidates = (
        select(Asset.id, Asset.local_taken_at, group.label("grp"), turn)
        .where(
            eligible,
            among,
            Asset.type.in_(asset_types(module_id)),
            Asset.is_trashed.is_(False),
            ~exists().where(
                ModuleRun.asset_id == Asset.id, ModuleRun.module_id == module_id, whole_photo()
            ),
        )
        .subquery()
    )
    ids = list(
        await db.scalars(
            select(candidates.c.id)
            .order_by(candidates.c.grp, candidates.c.turn, candidates.c.local_taken_at.desc())
            .limit(limit)
        )
    )
    assets = {a.id: a for a in await db.scalars(select(Asset).where(Asset.id.in_(ids)))}
    # Workers take jobs of equal priority by creation time: keep the turns in that order.
    start = datetime.now(UTC)
    count = 0
    for asset in (assets[i] for i in ids):
        job = Job(
            kind=MODULE_JOB,
            account_id=asset.account_id,
            module_id=module_id,
            priority=priority,
            payload={"asset_id": str(asset.id)},
            created_at=start + timedelta(microseconds=count),
        )
        db.add(job)
        await db.flush()
        db.add(ModuleRun(asset_id=asset.id, module_id=module_id, job_id=job.id, status="queued"))
        count += 1
    await db.commit()
    return count


async def paused_modules(db: AsyncSession) -> dict[str, datetime | None]:
    """Modules whose background runs are paused now, with the end of the pause (None: until
    resumed); `ALL_MODULES` among them pauses every one."""
    rows = await db.scalars(
        select(ModulePause).where(
            or_(ModulePause.until.is_(None), ModulePause.until > datetime.now(UTC))
        )
    )
    return {row.module_id: row.until for row in rows}


def is_paused(paused: dict[str, datetime | None], module_id: str) -> bool:
    return ALL_MODULES in paused or module_id in paused


async def set_paused(
    db: AsyncSession, module_id: str, paused: bool, minutes: int | None = None
) -> None:
    """Pauses (until resumed, or for so many minutes) or resumes the background runs of a
    module, or of all (`ALL_MODULES`). Pausing again sets the new end."""
    # Pauses that are over are of no use any more.
    await db.execute(delete(ModulePause).where(ModulePause.until <= datetime.now(UTC)))
    row = await db.get(ModulePause, module_id)
    if paused:
        until = datetime.now(UTC) + timedelta(minutes=minutes) if minutes else None
        if row is None:
            db.add(ModulePause(module_id=module_id, until=until))
        else:
            row.paused_at, row.until = datetime.now(UTC), until
    elif row is not None:
        await db.delete(row)
    await db.commit()


async def resume_all(db: AsyncSession) -> None:
    await db.execute(delete(ModulePause))
    await db.commit()


def _not_paused(paused: dict[str, datetime | None]) -> ColumnElement[bool]:
    """Jobs a worker may take: automatic jobs of a paused module wait, runs by hand go."""
    if ALL_MODULES in paused:
        return Job.priority >= PRIORITY_USER
    if paused:
        return or_(Job.priority >= PRIORITY_USER, Job.module_id.not_in(list(paused)))
    return true()


async def forget_results(db: AsyncSession, asset_ids: list[UUID]) -> None:
    """The image of these photos changed (rotated or edited in Immich): the results and vectors
    of the worker modules no longer describe it, so the photos count as never run (automatic runs
    take them again). Runs still in the queue or running are left alone."""
    await db.execute(
        delete(ModuleRun).where(ModuleRun.asset_id.in_(asset_ids), ModuleRun.status.not_in(ACTIVE))
    )
    await db.execute(
        delete(DetailMatch).where(
            or_(DetailMatch.asset_id.in_(asset_ids), DetailMatch.other_id.in_(asset_ids))
        )
    )


async def run_counts(db: AsyncSession, account: Account) -> dict[str, dict[str, int]]:
    """Module -> status -> number of photos of the account, by their latest run."""
    latest = (
        select(ModuleRun.module_id, ModuleRun.status)
        .join(Asset, Asset.id == ModuleRun.asset_id)
        .where(Asset.account_id == account.id, Asset.is_trashed.is_(False), whole_photo())
        .ext(distinct_on(ModuleRun.asset_id, ModuleRun.module_id))
        .order_by(ModuleRun.asset_id, ModuleRun.module_id, ModuleRun.created_at.desc())
        .subquery()
    )
    rows = await db.execute(
        select(latest.c.module_id, latest.c.status, func.count()).group_by(
            latest.c.module_id, latest.c.status
        )
    )
    counts: dict[str, dict[str, int]] = {}
    for module_id, status, count in rows:
        counts.setdefault(module_id, {})[status] = count
    return counts


async def failure_counts(db: AsyncSession, account: Account) -> dict[str, dict[str, int]]:
    """Module -> failure code -> number of photos of the account whose latest run failed so."""
    rows = await db.execute(
        select(ModuleRun.module_id, ModuleRun.error_code, func.count())
        .join(Asset, Asset.id == ModuleRun.asset_id)
        .where(Asset.account_id == account.id, Asset.is_trashed.is_(False), _latest_failed())
        .group_by(ModuleRun.module_id, ModuleRun.error_code)
    )
    counts: dict[str, dict[str, int]] = {}
    for module_id, code, count in rows:
        counts.setdefault(module_id, {})[code or MODULE_ERROR] = count
    return counts


def latest_run_failed(module_id: str | None, code: str | None = None) -> ColumnElement[bool]:
    """For a query over assets: the asset's latest run of the module (None: of any module)
    failed (with this code)."""
    conditions = [ModuleRun.asset_id == Asset.id]
    if module_id is not None:
        conditions.append(ModuleRun.module_id == module_id)
    if code is not None:
        conditions.append(ModuleRun.error_code == code)
    return exists().where(*conditions, _latest_failed())


def _latest_failed() -> ColumnElement[bool]:
    newer = aliased(ModuleRun)
    return and_(
        ModuleRun.status == "failed",
        whole_photo(),
        ~exists().where(
            newer.asset_id == ModuleRun.asset_id,
            newer.module_id == ModuleRun.module_id,
            newer.region.is_(None),
            newer.created_at > ModuleRun.created_at,
        ),
    )


async def rerun_failed(db: AsyncSession, account: Account, module_id: str, code: str | None) -> int:
    """Queues the module again on the account's photos whose latest run of it failed."""
    assets = list(
        await db.scalars(
            select(Asset)
            .where(Asset.account_id == account.id, latest_run_failed(module_id, code))
            .order_by(Asset.local_taken_at.desc())
        )
    )
    for asset in assets:
        await enqueue_module(db, asset, module_id)
    return len(assets)


async def register(
    db: AsyncSession,
    name: str,
    modules: list[str],
    device: str,
    version: str,
    instance_id: UUID | None = None,
    active_within: timedelta = timedelta(minutes=3),
) -> Worker:
    """Registers the worker under its name, reusing the row of an earlier start.

    Refused while another running process (another computer, say) holds the name: both would
    share one row, and stopping one would show the other as gone.
    """
    worker = await db.scalar(select(Worker).where(Worker.name == name).with_for_update())
    now = datetime.now(UTC)
    if worker is None:
        worker = Worker(name=name, registered_at=now)
        db.add(worker)
    elif (
        instance_id is not None
        and worker.instance_id is not None
        and worker.instance_id != instance_id
        and worker.online
        and worker.last_seen_at >= now - active_within
    ):
        await db.rollback()
        raise ApiError(409, "worker_name_taken", name=name)
    worker.instance_id = instance_id
    worker.modules = modules
    worker.device = device
    worker.version = version
    worker.last_seen_at = now
    worker.online = True
    worker.state = worker.state_module = worker.state_since = None
    # A worker registers when it starts: what its row still runs is left from a process that
    # was killed before it could say goodbye (with a kept id, a restart is let in at once).
    if worker.id is not None:
        jobs = await db.scalars(
            select(Job).where(Job.worker_id == worker.id, Job.status == "running").with_for_update()
        )
        for job in jobs:
            await _requeue_or_drop(db, job)
    await db.commit()
    return worker


async def set_state(db: AsyncSession, worker: Worker, state: str, module: str | None) -> None:
    """Records what the worker is doing; the time counts from the last change."""
    now = datetime.now(UTC)
    if (worker.state, worker.state_module) != (state, module):
        worker.state, worker.state_module, worker.state_since = state, module, now
    worker.last_seen_at = now
    worker.online = True
    await db.commit()


async def lease(
    db: AsyncSession,
    worker: Worker,
    modules: list[str],
    lease_s: int,
    gpu_elsewhere: frozenset[str] = frozenset(),
) -> Lease | None:
    """Takes the most urgent job of the given modules, including ones whose lease ran out.

    Runs started by hand come first; then the modules in the order the worker lists them (so a
    worker short of memory can finish one module's queue before it loads the next model).
    Background jobs of paused modules stay in the queue. `gpu_elsewhere`: the pair modules a
    worker with a GPU takes now (`taken_by_gpu`): a worker without one leaves them to it.
    """
    # Not the modules turned off for it on the Processing page.
    modules = [m for m in modules if m not in (worker.disabled_modules or [])]
    if not modules:
        await db.commit()
        return None
    # Comparing a photo with twenty others takes a couple of seconds on a GPU and most of a
    # minute on a CPU: without a GPU a worker takes only the comparisons started by hand, and
    # those only while no worker with a GPU is there to take them (D-265).
    heavy = (
        true()
        if has_gpu(worker)
        else or_(
            Job.module_id.not_in(PAIR_MODULES),
            and_(Job.priority >= PRIORITY_USER, Job.module_id.not_in(sorted(gpu_elsewhere))),
        )
    )
    module_order = case({module: i for i, module in enumerate(modules)}, value=Job.module_id)
    paused = await paused_modules(db)
    now = datetime.now(UTC)
    # Outside its hours a worker takes only the jobs started by hand (D-238).
    zone, _ = schedule.server_zone()
    in_hours = (
        true()
        if schedule.is_open(worker.schedule, now.astimezone(zone))
        else Job.priority >= PRIORITY_USER
    )
    worker.last_seen_at = now
    worker.online = True
    while True:
        job = await db.scalar(
            select(Job)
            .where(
                Job.kind == MODULE_JOB,
                Job.module_id.in_(modules),
                _not_paused(paused),
                or_(
                    Job.status == "queued",
                    and_(Job.status == "running", Job.lease_until < now),
                ),
                ~waiting_for_pin(),
                heavy,
                in_hours,
            )
            .order_by(Job.priority.desc(), module_order, Job.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            await db.commit()
            return None
        run = await _run_of(db, job)
        if run is None:
            # Its photo is gone (`drop_orphan_jobs`): nothing to run.
            await db.delete(job)
            await db.flush()
            continue
        if job.attempts >= job.max_attempts:
            # Lease ran out on the last attempt: the job keeps crashing or hanging its workers.
            _finish(job, run, "failed", error=LEASE_EXPIRED, code=LEASE_EXPIRED)
            continue
        job.status = "running"
        job.attempts += 1
        job.worker_id = worker.id
        job.lease_until = now + timedelta(seconds=lease_s)
        job.started_at = job.started_at or now
        run.status = "running"
        run.worker_id = worker.id
        await db.commit()
        return Lease(job, run)


async def leased_job(db: AsyncSession, worker: Worker, job_id: UUID) -> Lease:
    """The job, if this worker still holds it; otherwise the worker must drop it."""
    job = await db.get(Job, job_id, with_for_update=True)
    if job is None or job.kind != MODULE_JOB:
        raise ApiError(404, "job_not_found")
    if job.worker_id != worker.id or job.status != "running":
        raise ApiError(409, "lease_lost")
    run = await _run_of(db, job)
    if run is None:
        # Its photo was removed while the worker ran it: the worker drops it, as a lost lease.
        await db.delete(job)
        await db.commit()
        raise ApiError(409, "lease_lost")
    worker.last_seen_at = datetime.now(UTC)
    return Lease(job, run)


async def heartbeat(db: AsyncSession, leased: Lease, lease_s: int) -> None:
    leased.job.lease_until = datetime.now(UTC) + timedelta(seconds=lease_s)
    await db.commit()


async def complete(
    db: AsyncSession,
    leased: Lease,
    module_version: str,
    candidates: list[dict[str, Any]],
    embedding: list[float] | None = None,
    orientation: list[float] | None = None,
    objects: dict[str, Any] | None = None,
) -> None:
    leased.run.module_version = module_version
    leased.run.candidates = candidates
    if embedding is not None:
        asset = await db.get(Asset, leased.run.asset_id)
        if asset is not None:
            await embeddings.store(db, leased.run, asset, module_version, embedding)
    if orientation is not None:
        turn = max(range(len(orientation)), key=lambda i: orientation[i])
        await db.merge(
            AssetOrientation(
                asset_id=leased.run.asset_id,
                run_id=leased.run.id,
                turn=turn,
                score=orientation[turn],
                probs=orientation,
                module_version=module_version,
                kept=False,
                created_at=datetime.now(UTC),
            )
        )
    if objects is not None:
        await db.merge(
            AssetObjects(
                asset_id=leased.run.asset_id,
                run_id=leased.run.id,
                groups=objects["groups"],
                found=objects["found"],
                labels=objects["labels"],
                module_version=module_version,
                created_at=datetime.now(UTC),
            )
        )
    _finish(leased.job, leased.run, "done")
    await db.commit()


async def complete_pairs(
    db: AsyncSession, leased: Lease, module_version: str, pairs: list[dict[str, Any]]
) -> None:
    """Keeps the answers about the photos the job named; answers about any other are dropped.

    Street-level images are no photos of the library: their answers stay with the run, for the
    card that asked (D-244)."""
    named = set(others_of(leased.job))
    if leased.job.module_id == STREET_MODULE:
        # Added to the answers of the comparisons before (searched around a matched image,
        # D-246): only the images not compared yet are sent. Answers of another version of the
        # module are dropped.
        before = await db.scalar(
            select(ModuleRun)
            .where(
                ModuleRun.asset_id == leased.run.asset_id,
                ModuleRun.module_id == STREET_MODULE,
                ModuleRun.status == "done",
                ModuleRun.module_version == module_version,
                ModuleRun.id != leased.run.id,
                whole_photo(),
            )
            .order_by(ModuleRun.finished_at.desc())
            .limit(1)
        )
        kept = {pair["other"]: pair for pair in (before.candidates if before else None) or []}
        kept.update({pair["other"]: pair for pair in pairs if pair["other"] in named})
        leased.run.candidates = list(kept.values())[-STREET_KEPT:]
        leased.run.module_version = module_version
        _finish(leased.job, leased.run, "done")
        await db.commit()
        return
    for pair in pairs:
        try:
            other = UUID(pair["other"])
        except ValueError:
            continue
        if pair["other"] not in named or await db.get(Asset, other) is None:
            continue
        await db.merge(
            DetailMatch(
                asset_id=leased.run.asset_id,
                other_id=other,
                matches=pair["matches"],
                inliers=pair["inliers"],
                lines=[list(line) for line in pair["lines"]],
                module_version=module_version,
                created_at=datetime.now(UTC),
                # With which masks (D-248): the key the job was leased with ("off" before 0.15).
                masked=pair.get("masked"),
                mask_key=leased.job.payload.get("mask_key", "off"),
            )
        )
    leased.run.module_version = module_version
    _finish(leased.job, leased.run, "done")
    await db.commit()


async def fail(db: AsyncSession, leased: Lease, error: str, retry: bool, code: str) -> None:
    """Puts the job back in the queue if it may succeed later, otherwise fails it."""
    job, run = leased.job, leased.run
    if retry and job.attempts < job.max_attempts:
        _requeue(job, run, refund=False)
        job.error = error
    else:
        _finish(job, run, "failed", error=error, code=code)
    await db.commit()


async def _run_of(db: AsyncSession, job: Job) -> ModuleRun | None:
    """The run of a module job; None once its photo is gone (the run goes with the photo, the
    job does not)."""
    return await db.scalar(select(ModuleRun).where(ModuleRun.job_id == job.id))


async def _requeue_or_drop(db: AsyncSession, job: Job) -> None:
    """Puts a job its worker no longer runs back in the queue; one whose photo is gone is
    dropped."""
    run = await _run_of(db, job)
    if run is None:
        await db.delete(job)
    else:
        _requeue(job, run, refund=True)


async def drop_orphan_jobs(db: AsyncSession, account_id: UUID) -> int:
    """Removes the account's module jobs still to run whose photo is gone: removing a photo
    removes its runs, not its jobs, and a worker cannot run a job without its run."""
    result = await db.execute(
        delete(Job)
        .where(
            Job.kind == MODULE_JOB,
            Job.account_id == account_id,
            Job.status.in_(ACTIVE),
            ~exists().where(ModuleRun.job_id == Job.id),
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount  # type: ignore[attr-defined,no-any-return]


def _requeue(job: Job, run: ModuleRun, refund: bool) -> None:
    job.status = run.status = "queued"
    job.worker_id = None
    job.lease_until = None
    if refund:
        job.attempts = max(job.attempts - 1, 0)


def _finish(
    job: Job, run: ModuleRun, status: str, error: str | None = None, code: str | None = None
) -> None:
    now = datetime.now(UTC)
    job.status = run.status = status
    job.error = run.error = error
    run.error_code = code
    job.finished_at = run.finished_at = now
    job.lease_until = None
