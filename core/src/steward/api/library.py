# SPDX-License-Identifier: AGPL-3.0-or-later
"""Library overview and synchronization with Immich."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from steward import (
    __version__,
    details,
    embeddings,
    module_display,
    schedule,
    time_fix,
    worker_queue,
    worker_refusals,
)
from steward.api.worker import RECOMMENDED_WORKER_VERSION
from steward.config import Settings
from steward.deps import CurrentAccount, DbDep, ImmichFactoryDep, SecretBoxDep, SettingsDep
from steward.errors import ApiError
from steward.immich import ImmichError, ImmichUnreachableError
from steward.jobs import SIMILAR_HINTS, SYNC, enqueue, last_full_similar_hints
from steward.models import Account, Job, Worker
from steward.modules import REMOTE_MODULES
from steward.schedule import DAYS, FULL_DAY
from steward.sync import library_counts

router = APIRouter(prefix="/library")


class JobOut(BaseModel):
    id: UUID
    kind: str
    status: str
    progress: dict[str, Any]
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: Job) -> "JobOut":
        return cls(
            id=job.id,
            kind=job.kind,
            status=job.status,
            progress=job.progress,
            error=job.error,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class Library(BaseModel):
    assets: int
    videos: int
    with_gps: int
    without_gps: int
    albums: int
    synced_at: datetime | None
    full_synced_at: datetime | None
    # When the automatic syncs are due (the scheduler looks once a minute); None: they are off.
    next_sync_at: datetime | None = None
    next_full_sync_at: datetime | None = None
    sync_job: JobOut | None
    # The badge "similar with a location" of the gallery: its last full pass, and the latest
    # pass (full or of new photos), if any.
    similar_hints_at: datetime | None = None
    similar_hints_job: JobOut | None = None


class WorkerOut(BaseModel):
    id: UUID
    name: str
    device: str
    modules: list[str]
    # Of `modules`, those turned off for it: it gets no jobs of them.
    disabled_modules: list[str] = []
    version: str
    last_seen_at: datetime
    active: bool
    # What it says it is doing (`worker_queue.WORKER_STATES`); None for older workers.
    state: str | None
    state_module: str | None
    state_since: datetime | None
    # When it gets background jobs (`steward.schedule`): 7 days of hour bits, Monday first;
    # None: always.
    schedule: list[int] | None = None
    # The schedule lets it take background jobs now; and when that changes next.
    in_hours: bool = True
    hours_change_at: datetime | None = None
    # The last summary of its cache (D-264): sizes in MB, lookups found; None from older workers.
    cache: dict[str, Any] | None = None


class ServerClock(BaseModel):
    """The clock schedules go by: the time zone of the server (`TZ`)."""

    # IANA name, e.g. "Europe/Berlin"; None when `TZ` is not set (then usually UTC).
    zone: str | None
    # Minutes ahead of UTC now.
    utc_offset_min: int


class RefusedWorkerOut(BaseModel):
    """A worker the core did not take: `worker_too_old` (update the worker) or `core_too_old`
    (update the server)."""

    name: str
    version: str
    reason: str
    at: datetime


class Pause(BaseModel):
    """Paused background runs: of every module, or of some."""

    all: bool
    modules: list[str]
    # When the pause of all modules, or of a module, ends by itself; absent: until resumed.
    all_until: datetime | None = None
    until: dict[str, datetime] = {}

    @classmethod
    def of(cls, paused: dict[str, datetime | None]) -> "Pause":
        modules = {m: until for m, until in paused.items() if m != worker_queue.ALL_MODULES}
        return cls(
            all=worker_queue.ALL_MODULES in paused,
            all_until=paused.get(worker_queue.ALL_MODULES),
            modules=sorted(modules),
            until={m: until for m, until in modules.items() if until is not None},
        )


class PauseRequest(BaseModel):
    # None: every module.
    module: str | None = None
    paused: bool
    # A pause for so many minutes (up to a week); None: until resumed.
    minutes: int | None = Field(default=None, ge=1, le=7 * 24 * 60)


class ModuleOut(BaseModel):
    id: str
    color: str
    shape: str


class AfterLocationOut(BaseModel):
    """What the looks after a location saved or undone did lately (`details.look_after_location`):
    photos waiting for a location looked at, comparisons of details queued, when the last one
    finished."""

    at: datetime
    neighbors: int
    queued: int


class Workers(BaseModel):
    workers: list[WorkerOut]
    # Every module workers can run, in the order they are shown.
    modules: list[ModuleOut]
    # Module -> status of the latest run -> number of photos of this account.
    runs: dict[str, dict[str, int]]
    # Module -> failure code -> photos whose latest run failed so.
    failures: dict[str, dict[str, int]]
    auto_modules: list[str]
    # Indexing module -> {"indexed", "located"}: photos with a location in its search index.
    index: dict[str, dict[str, int]]
    pause: Pause
    # Workers refused lately because one side is too old for the other.
    refused: list[RefusedWorkerOut]
    # A worker older than this is offered an update (`api.worker.RECOMMENDED_WORKER_VERSION`).
    worker_recommended: str = ""
    # Version of this core: an active worker with an older one can be updated.
    core_version: str
    # Queued jobs of this account's locked photos: they wait until the folder is opened.
    locked_waiting: int = 0
    clock: ServerClock | None = None
    # The last 24 hours; None when no location was saved or undone in them.
    after_location: AfterLocationOut | None = None


class RerunRequest(BaseModel):
    # Failure code (`worker_queue.FAILURE_CODES`); None: every failed photo.
    code: str | None = None


class RerunResult(BaseModel):
    queued: int


class SyncRequest(BaseModel):
    # None: decided automatically (full once a day, otherwise incremental).
    full: bool | None = None


def next_syncs(account: Account, settings: Settings) -> tuple[datetime | None, datetime | None]:
    """When the next automatic sync and the next full one are due (`JobRunner.schedule_syncs`).

    A due time in the past means the sync is waiting for the scheduler or already running.
    """
    if not settings.run_jobs or settings.sync_interval_minutes <= 0:
        return None, None
    now = datetime.now(UTC)
    if account.synced_at is None:
        return now, now
    next_sync = account.synced_at + timedelta(minutes=settings.sync_interval_minutes)
    if account.full_synced_at is None:
        return next_sync, next_sync
    # An automatic sync becomes full once the full one is old enough.
    full_due = account.full_synced_at + timedelta(hours=settings.full_sync_interval_hours)
    return next_sync, max(next_sync, full_due)


@router.get("")
async def get_library(account: CurrentAccount, db: DbDep, settings: SettingsDep) -> Library:
    job = await db.scalar(
        select(Job)
        .where(Job.account_id == account.id, Job.kind == SYNC)
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    next_sync_at, next_full_sync_at = next_syncs(account, settings)
    hints_job = await db.scalar(
        select(Job)
        .where(Job.account_id == account.id, Job.kind == SIMILAR_HINTS)
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    return Library(
        **await library_counts(db, account),
        synced_at=account.synced_at,
        full_synced_at=account.full_synced_at,
        next_sync_at=next_sync_at,
        next_full_sync_at=next_full_sync_at,
        sync_job=JobOut.of(job) if job else None,
        similar_hints_at=await last_full_similar_hints(db, account.id),
        similar_hints_job=JobOut.of(hints_job) if hints_job else None,
    )


@router.post("/sync", status_code=202)
async def start_sync(body: SyncRequest, account: CurrentAccount, db: DbDep) -> JobOut:
    job = await enqueue(db, SYNC, account.id, {"full": body.full})
    return JobOut.of(job)


@router.post("/similar-hints", status_code=202)
async def start_similar_hints(account: CurrentAccount, db: DbDep) -> JobOut:
    """A full pass of the badge "similar with a location" now, as the daily one."""
    job = await enqueue(db, SIMILAR_HINTS, account.id, {"full": True})
    return JobOut.of(job)


@router.get("/workers")
async def get_workers(
    account: CurrentAccount, db: DbDep, settings: SettingsDep, request: Request
) -> Workers:
    """Workers known to this installation and the progress of module runs on this library."""
    refusals: worker_refusals.WorkerRefusals = request.app.state.worker_refusals
    since = datetime.now(UTC) - timedelta(minutes=settings.worker_active_minutes)
    # A steady order (D-250): the workers at work first, then the others, each by name; not by
    # the last request, which changed the order at every heartbeat.
    workers = sorted(
        await db.scalars(select(Worker)),
        key=lambda w: (not (w.online and w.last_seen_at >= since), w.name.casefold()),
    )
    zone, zone_name = schedule.server_zone()
    local_now = datetime.now(zone)
    offset = local_now.utcoffset() or timedelta()
    return Workers(
        workers=[
            WorkerOut(
                id=w.id,
                name=w.name,
                device=w.device,
                modules=w.modules,
                disabled_modules=[m for m in (w.disabled_modules or []) if m in w.modules],
                version=w.version,
                last_seen_at=w.last_seen_at,
                active=(active := w.online and w.last_seen_at >= since),
                state=w.state if active else None,
                state_module=w.state_module if active else None,
                state_since=w.state_since if active else None,
                schedule=w.schedule,
                in_hours=schedule.is_open(w.schedule, local_now),
                hours_change_at=schedule.next_change(w.schedule, local_now),
                cache=w.cache,
            )
            for w in workers
        ],
        modules=[ModuleOut(id=m.id, color=m.color, shape=m.shape) for m in REMOTE_MODULES.values()],
        runs=await worker_queue.run_counts(db, account),
        failures=await worker_queue.failure_counts(db, account),
        auto_modules=settings.auto_module_ids,
        index={
            module_id: await embeddings.index_counts(db, account, module_id)
            for module_id in worker_queue.INDEXING_MODULES
        },
        pause=Pause.of(await worker_queue.paused_modules(db)),
        refused=[
            RefusedWorkerOut(name=r.name, version=r.version, reason=r.reason, at=r.at)
            for r in refusals.recent(timedelta(minutes=settings.worker_active_minutes))
        ],
        core_version=__version__,
        worker_recommended=RECOMMENDED_WORKER_VERSION,
        locked_waiting=await worker_queue.waiting_for_pin_count(db, account),
        clock=ServerClock(zone=zone_name, utc_offset_min=int(offset.total_seconds() // 60)),
        after_location=AfterLocationOut(**summary)
        if (summary := await details.after_location_summary(db, account.id))
        else None,
    )


@router.delete("/workers/{worker_id}", status_code=204)
async def forget_worker(
    worker_id: UUID, account: CurrentAccount, db: DbDep, settings: SettingsDep
) -> None:
    """Removes a worker that is not connected from the list; if it comes back, it registers
    anew. Workers not seen for 30 days are removed by themselves."""
    worker = await db.get(Worker, worker_id)
    if worker is None:
        raise ApiError(404, "worker_not_found")
    since = datetime.now(UTC) - timedelta(minutes=settings.worker_active_minutes)
    if worker.online and worker.last_seen_at >= since:
        raise ApiError(409, "worker_active")
    await worker_queue.forget_worker(db, worker)


class WorkerSetup(BaseModel):
    """What the commands of "Add a device" need. The worker token is the shared secret of all
    workers: only an administrator of Immich gets it; others fill it in from the server's .env."""

    admin: bool
    # None: not an administrator, or no token on the server (`token_set` tells which).
    token: str | None
    token_set: bool
    # The version to install from source: its Git tag.
    version: str


@router.get("/worker-setup")
async def worker_setup(
    account: CurrentAccount,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> WorkerSetup:
    """Asks Immich each time whether the user is an administrator: a role taken away there
    counts at once."""
    assert settings.immich_url is not None  # guaranteed by SecretBoxDep
    try:
        async with factory(settings.immich_url, box.decrypt(account.api_key_encrypted)) as client:
            admin = (await client.current_user()).is_admin
    except ImmichUnreachableError as exc:
        raise ApiError(502, "immich_unreachable") from exc
    except ImmichError as exc:
        raise ApiError(502, "immich_error") from exc
    token = settings.worker_token.get_secret_value() if settings.worker_token else None
    return WorkerSetup(
        admin=admin,
        token=token if admin else None,
        token_set=token is not None,
        version=__version__,
    )


class WorkerModuleSwitch(BaseModel):
    module: str = Field(max_length=32)
    enabled: bool


@router.put("/workers/{worker_id}/modules", status_code=204)
async def switch_worker_module(
    worker_id: UUID, body: WorkerModuleSwitch, account: CurrentAccount, db: DbDep
) -> None:
    """Turns a module of a worker on or off: off, the worker gets no jobs of it (the queue waits
    for another worker); takes effect with its next job, no restart."""
    worker = await db.get(Worker, worker_id, with_for_update=True)
    if worker is None:
        raise ApiError(404, "worker_not_found")
    disabled = [m for m in (worker.disabled_modules or []) if m != body.module]
    if not body.enabled:
        disabled.append(body.module)
    worker.disabled_modules = sorted(disabled)
    await db.commit()


class WorkerSchedule(BaseModel):
    # 7 days, Monday first, of 24 hour bits; None: always.
    schedule: list[Annotated[int, Field(ge=0, le=FULL_DAY)]] | None = Field(
        min_length=DAYS, max_length=DAYS
    )


@router.put("/workers/{worker_id}/schedule", status_code=204)
async def set_worker_schedule(
    worker_id: UUID, body: WorkerSchedule, account: CurrentAccount, db: DbDep
) -> None:
    """The hours a worker gets background jobs, by the clock of the server; jobs started by
    hand it takes at any hour. Takes effect with its next job, no restart."""
    worker = await db.get(Worker, worker_id, with_for_update=True)
    if worker is None:
        raise ApiError(404, "worker_not_found")
    worker.schedule = schedule.normalized(body.schedule)
    await db.commit()


@router.get("/details/reset")
async def details_reset_count(account: CurrentAccount, db: DbDep) -> dict[str, int]:
    """How many photos the details module would compare again after a reset."""
    return {"photos": await details.reset_count(db, account.id)}


@router.post("/details/reset")
async def reset_details(account: CurrentAccount, db: DbDep) -> dict[str, int]:
    """Forgets every comparison of details: the module compares the photos again by itself, with
    the masks of the settings now (D-250)."""
    return {"photos": await details.reset(db, account.id)}


@router.get("/pause")
async def get_pause(account: CurrentAccount, db: DbDep) -> Pause:
    """Paused modules; the pause is for the whole installation, as the workers are."""
    return Pause.of(await worker_queue.paused_modules(db))


@router.put("/pause")
async def set_pause(body: PauseRequest, account: CurrentAccount, db: DbDep) -> Pause:
    """Pauses or resumes the background runs of a worker module, or of all of them."""
    if body.module is not None and body.module not in REMOTE_MODULES:
        raise ApiError(404, "module_not_found")
    await worker_queue.set_paused(
        db, body.module or worker_queue.ALL_MODULES, body.paused, body.minutes
    )
    return Pause.of(await worker_queue.paused_modules(db))


@router.delete("/pause")
async def resume_all(account: CurrentAccount, db: DbDep) -> Pause:
    """Resumes every module, whether paused one by one or all together."""
    await worker_queue.resume_all(db)
    return Pause.of({})


class ModuleDisplayItem(BaseModel):
    module: str
    hidden: bool = False


@router.get("/module-display")
async def get_module_display(account: CurrentAccount, db: DbDep) -> list[ModuleDisplayItem]:
    """The order of the modules in the photo card of this account and the hidden ones."""
    return [ModuleDisplayItem(**vars(d)) for d in await module_display.get(db, account.id)]


@router.put("/module-display")
async def set_module_display(
    body: list[ModuleDisplayItem], account: CurrentAccount, db: DbDep
) -> list[ModuleDisplayItem]:
    """Stores the order (every module once, first shown first) and which modules are hidden."""
    displays = [module_display.Display(item.module, item.hidden) for item in body]
    saved = await module_display.save(db, account.id, displays)
    return [ModuleDisplayItem(**vars(d)) for d in saved]


@router.post("/modules/{module_id}/rerun-failed")
async def rerun_failed(
    module_id: str, body: RerunRequest, account: CurrentAccount, db: DbDep, settings: SettingsDep
) -> RerunResult:
    """Runs the module again on this library's photos whose latest run of it failed."""
    if module_id not in REMOTE_MODULES or module_id == worker_queue.STREET_MODULE:
        # Street-level images are compared again from the card, with the images it shows.
        raise ApiError(404, "module_not_found")
    if module_id == details.MODULE_ID:
        queued = await details.rerun_failed(db, account.id, settings, body.code)
        return RerunResult(queued=queued)
    return RerunResult(queued=await worker_queue.rerun_failed(db, account, module_id, body.code))


class MovedPhotoOut(BaseModel):
    id: UUID
    file_name: str
    # The clock of the camera, and the time Immich shows instead (moved to the zone of the place).
    clock: datetime
    shown: datetime
    time_zone: str | None


class MovedTimesOut(BaseModel):
    count: int
    # The latest of them.
    photos: list[MovedPhotoOut]
    # A job fixing them is queued or running; and what the last one did.
    fixing: bool
    last: dict[str, Any] | None


@router.get("/moved-times")
async def moved_times(account: CurrentAccount, db: DbDep) -> MovedTimesOut:
    """The photos Immich shows moved from their camera clock (D-322): no zone of their own, and
    a location set later. Fixed in Immich by `POST /moved-times/fix`."""
    count, latest = await time_fix.moved(db, account.id)
    jobs = list(
        await db.scalars(
            select(Job)
            .where(Job.kind == time_fix.JOB_KIND, Job.account_id == account.id)
            .order_by(Job.created_at.desc())
            .limit(5)
        )
    )
    done = next((j for j in jobs if j.status in ("done", "failed")), None)
    return MovedTimesOut(
        count=count,
        photos=[
            MovedPhotoOut(
                id=a.id,
                file_name=a.original_file_name,
                clock=a.local_taken_at,
                shown=a.immich_local_at,
                time_zone=a.time_zone,
            )
            for a in latest
        ],
        fixing=any(j.status in ("queued", "running") for j in jobs),
        last=done.progress | {"status": done.status, "error": done.error} if done else None,
    )


@router.post("/moved-times/fix", status_code=202)
async def fix_moved_times(account: CurrentAccount, db: DbDep) -> dict[str, int]:
    """Writes the date of the photos Immich moved, with the offset of their zone: Immich shows
    their camera clock again (`time_fix`)."""
    return {"queued": await time_fix.queue_moved(db, account.id)}
