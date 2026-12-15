# SPDX-License-Identifier: AGPL-3.0-or-later
"""Background jobs stored in PostgreSQL and executed inside the core process.

Jobs of workers (ML modules) live in the same table but are leased through the worker API
(steward.worker_queue); the runner here only takes the kinds it has handlers for.
"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx2
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from steward import (
    backup,
    details,
    locked,
    masks,
    orientation,
    partners,
    rotation,
    similar_hints,
    time_fix,
    time_write,
    updates,
    view_groups,
    worker_queue,
)
from steward.config import Settings
from steward.crypto import SecretBox
from steward.deps import ImmichClientFactory
from steward.errors import ApiError
from steward.immich import (
    ImmichAuthError,
    ImmichError,
    ImmichPermissionError,
    ImmichUnreachableError,
)
from steward.models import Account, Asset, AssetOrientation, Job, LockedFolder
from steward.sync import sync_account

log = logging.getLogger(__name__)

SYNC = "sync"
ROTATE = rotation.JOB_KIND
SIMILAR_HINTS = "similar_hints"
# A full pass of the similar-photos badge once a day (new locations change it for other photos).
SIMILAR_HINTS_FULL_EVERY = timedelta(hours=24)
ACTIVE_STATUSES = ("queued", "running")
IDLE_POLL_S = 2.0
SCHEDULE_EVERY_S = 60.0


async def enqueue(
    db: AsyncSession, kind: str, account_id: UUID | None, payload: dict[str, Any] | None = None
) -> Job:
    """Adds a job unless one of the same kind is already queued or running for the account."""
    existing = await db.scalar(
        select(Job).where(
            Job.kind == kind, Job.account_id == account_id, Job.status.in_(ACTIVE_STATUSES)
        )
    )
    if existing is not None:
        return existing
    job = Job(kind=kind, account_id=account_id, payload=payload or {})
    db.add(job)
    await db.commit()
    return job


async def add(
    db: AsyncSession,
    kind: str,
    account_id: UUID,
    payload: dict[str, Any],
    priority: int = 0,
) -> Job:
    """Adds a job even when one of the same kind is already queued (each has its own photos)."""
    job = Job(kind=kind, account_id=account_id, payload=payload, priority=priority)
    db.add(job)
    await db.commit()
    return job


@dataclass
class JobContext:
    job: Job
    db: AsyncSession
    settings: Settings
    immich_factory: ImmichClientFactory
    report: Callable[[dict[str, Any]], Awaitable[None]]


JobHandler = Callable[[JobContext], Awaitable[dict[str, Any]]]


async def run_sync(ctx: JobContext) -> dict[str, Any]:
    settings = ctx.settings
    if settings.immich_url is None or settings.secret_key is None:
        raise JobError("server_not_configured")
    account = await ctx.db.get(Account, ctx.job.account_id)
    if account is None:
        raise JobError("account_not_found")
    full = ctx.job.payload.get("full")
    if full is None:  # automatic: a full sync once per `full_sync_interval_hours`
        due = datetime.now(UTC) - timedelta(hours=settings.full_sync_interval_hours)
        full = account.full_synced_at is None or account.full_synced_at < due
    box = SecretBox(settings.secret_key.get_secret_value())
    api_key = box.decrypt(account.api_key_encrypted)
    folder = await ctx.db.get(LockedFolder, account.id)
    try:
        opened = await locked.open_session(ctx.db, box, ctx.immich_factory, settings, account.id)
        async with ctx.immich_factory(settings.immich_url, api_key) as client:
            try:
                stats = await sync_account(
                    ctx.db,
                    client,
                    account,
                    full=bool(full),
                    on_progress=ctx.report,
                    folder=folder,
                    locked_client=opened[1] if opened else None,
                )
                # Who shares their photos with the account now (D-269).
                try:
                    await partners.refresh(ctx.db, client, account)
                except ImmichError as exc:
                    log.warning("cannot ask Immich for the partners: %s", exc)
            finally:
                if opened:
                    await opened[1].aclose()
    except ImmichAuthError as exc:
        raise JobError("immich_invalid_api_key") from exc
    except ImmichPermissionError as exc:
        raise JobError("immich_missing_permissions") from exc
    except ImmichUnreachableError as exc:
        raise JobError("immich_unreachable") from exc
    return stats.as_dict()


# Photos turned before waiting for their new thumbnails together.
ROTATE_CHUNK = 8


async def run_rotate(ctx: JobContext) -> dict[str, Any]:
    """Turns the photos of the payload in Immich (`rotation`); videos are left as they are.

    Only the photos the job claimed are turned: one already in another rotate job is left out
    (`busy`), so that two turns never add up. The progress keeps the photos already turned and the
    one being turned with its rotation from before: a job run again after a restart does not turn
    any of them twice. A job from the list of turned photos (`turned`) turns a photo only while the
    list still offers it with that turn (`skipped` otherwise).
    """
    settings = ctx.settings
    if settings.immich_url is None or settings.secret_key is None:
        raise JobError("server_not_configured")
    account = await ctx.db.get(Account, ctx.job.account_id)
    if account is None:
        raise JobError("account_not_found")
    payload = ctx.job.payload
    turn = int(payload["turn"])
    ids = [UUID(i) for i in payload["asset_ids"]]
    done_before = set(ctx.job.progress.get("done_ids", []))
    pending = ctx.job.progress.get("pending")
    assets = {
        a.id: a
        for a in await ctx.db.scalars(
            select(Asset).where(Asset.id.in_(ids), Asset.account_id == account.id)
        )
    }
    # Jobs queued before 0.13.2 claimed nothing: they turn all their photos, as then.
    legacy = "claimed" not in payload
    photos = [
        assets[i]
        for i in ids
        if i in assets
        and assets[i].type == "IMAGE"
        and (legacy or assets[i].turning_job_id == ctx.job.id or str(i) in done_before)
    ]
    offered = await _offered_turns(ctx.db, photos) if payload.get("turned") else None
    progress: dict[str, Any] = {
        "total": len(photos),
        "videos": sum(1 for a in assets.values() if a.type != "IMAGE"),
        "missing": len(ids) - len(assets),
        # Chosen, but in another rotate job already (counted when the job was queued).
        "busy": int(payload.get("busy", 0)),
        "failed": 0,
        "skipped": int(ctx.job.progress.get("skipped", 0)),
        "done_ids": sorted(done_before),
    }
    progress["done"] = len(progress["done_ids"]) - progress["skipped"]
    await ctx.report(progress)
    todo = [a for a in photos if str(a.id) not in done_before]
    box = SecretBox(settings.secret_key.get_secret_value())
    try:
        # Locked photos are turned with the session of the folder, only while it is open.
        immich = await locked.client_for(ctx.db, box, ctx.immich_factory, settings, account, todo)
    except ApiError as exc:
        raise JobError(exc.code) from exc

    async def leave(asset: Asset) -> None:
        """The photo is through with this job: free for other turns again."""
        if asset.turning_job_id == ctx.job.id:
            asset.turning_job_id = None
        await ctx.db.commit()

    try:
        async with immich as client:
            for start in range(0, len(todo), ROTATE_CHUNK):
                before: dict[Asset, str | None] = {}
                for asset in todo[start : start + ROTATE_CHUNK]:
                    # The photo being turned when the core stopped: its rotation tells whether
                    # Immich took the turn.
                    resumed = pending is not None and pending.get("id") == str(asset.id)
                    if not resumed and offered is not None and offered.get(asset.id) != turn:
                        # Turned or kept meanwhile, or looked at anew: the list no longer offers it.
                        progress["skipped"] += 1
                        progress["done_ids"].append(str(asset.id))
                        await leave(asset)
                        await ctx.report(progress)
                        continue
                    try:
                        edits = await client.asset_edits(asset.immich_id)
                        angle = rotation.angle_of(edits)
                        if resumed and pending is not None and pending.get("angle") != angle:
                            # Turned just before the core stopped: not again.
                            await rotation.drop_orientation(ctx.db, asset)
                            before[asset] = None
                        else:
                            progress["pending"] = {"id": str(asset.id), "angle": angle}
                            await ctx.report(progress)
                            before[asset] = await rotation.apply_turn(
                                ctx.db, client, asset, turn, edits
                            )
                    except (ImmichAuthError, ImmichPermissionError, ImmichUnreachableError):
                        raise
                    except ImmichError:
                        log.warning("could not turn asset %s", asset.id, exc_info=True)
                        progress["failed"] += 1
                        progress.pop("pending", None)
                        await leave(asset)
                        await ctx.report(progress)
                        continue
                    progress.pop("pending", None)
                    progress["done_ids"].append(str(asset.id))
                    progress["done"] += 1
                    await leave(asset)
                    await ctx.report(progress)
                if before:
                    await rotation.await_thumbnails(ctx.db, client, before)
    except ImmichAuthError as exc:
        raise JobError("immich_invalid_api_key") from exc
    except ImmichPermissionError as exc:
        raise JobError("immich_missing_permissions") from exc
    except ImmichUnreachableError as exc:
        raise JobError("immich_unreachable") from exc
    return progress


async def _offered_turns(db: AsyncSession, photos: list[Asset]) -> dict[UUID, int]:
    """Photo -> the turn the list of turned photos offers for it now (degrees clockwise)."""
    rows = await db.execute(
        select(AssetOrientation.asset_id, AssetOrientation.turn).where(
            AssetOrientation.asset_id.in_([a.id for a in photos]),
            AssetOrientation.kept.is_(False),
        )
    )
    return {
        asset_id: orientation.FIX[quarter]
        for asset_id, quarter in rows
        if quarter in orientation.FIX
    }


class JobError(Exception):
    """Expected failure; the message is an error code shown (translated) in the UI."""


async def run_similar_hints(ctx: JobContext) -> dict[str, Any]:
    """The badge "similar with a location" (`similar_hints`): all photos or only the new ones."""
    account_id = ctx.job.account_id
    if account_id is None:
        raise JobError("account_not_found")
    payload = ctx.job.payload
    full = bool(payload.get("full"))
    result = await similar_hints.refresh(
        ctx.db,
        account_id,
        ctx.settings,
        full=full,
        after=UUID(payload["after"]) if payload.get("after") else None,
        done_before=int(payload.get("photos", 0)),
        confident_before=int(payload.get("confident", 0)),
        on_progress=ctx.report,
    )
    if result["left"]:
        # Queued after the jobs waiting now: a long pass does not hold them up.
        await add(
            ctx.db,
            SIMILAR_HINTS,
            account_id,
            {
                "full": full,
                "after": result["after"],
                "photos": result["photos"],
                "confident": result["confident"],
            },
        )
    return result


async def last_full_similar_hints(
    db: AsyncSession, account_id: UUID, *, failed_too: bool = False
) -> datetime | None:
    """When the last full pass of the similar-photos badge finished (`failed_too`: or failed, so
    that a failing pass is not tried again every minute)."""
    statuses = ("done", "failed") if failed_too else ("done",)
    return await db.scalar(
        select(func.max(Job.finished_at)).where(
            Job.kind == SIMILAR_HINTS,
            Job.account_id == account_id,
            Job.status.in_(statuses),
            Job.payload["full"].as_boolean().is_(True),
        )
    )


async def run_view_groups(ctx: JobContext) -> dict[str, Any]:
    """Groups of photos of one view (`view_groups`): a while of searching neighbors, then the
    groups; queues the next job itself while photos are left to search."""
    account_id = ctx.job.account_id
    if account_id is None:
        raise JobError("account_not_found")
    result = await view_groups.run(ctx.db, account_id, ctx.job.payload, on_progress=ctx.report)
    if result["left"]:
        # Queued after the jobs waiting now: a long first pass does not hold them up.
        await add(ctx.db, view_groups.JOB_KIND, account_id, ctx.job.payload)
    return result


async def run_after_location(ctx: JobContext) -> dict[str, Any]:
    """The photos near the ones whose location was just set or undone
    (`details.look_after_location`); the rest of a long list in the next job."""
    account_id = ctx.job.account_id
    if account_id is None:
        raise JobError("account_not_found")
    ids = [UUID(i) for i in ctx.job.payload.get("asset_ids") or []]
    result = await details.look_after_location(ctx.db, ctx.settings, ids, on_progress=ctx.report)
    left = result.pop("left")
    if left:
        photos = list(await ctx.db.scalars(select(Asset).where(Asset.id.in_(left))))
        await details.after_location(ctx.db, photos)
    return result


async def run_fix_times(ctx: JobContext) -> dict[str, Any]:
    """The dates of the photos Immich moved from their camera clock, written with the offset of
    their zone (`time_fix`, D-322): after a location Steward wrote or undid, or from the list of
    the Status page."""
    settings = ctx.settings
    if settings.immich_url is None or settings.secret_key is None:
        raise JobError("server_not_configured")
    account = await ctx.db.get(Account, ctx.job.account_id)
    if account is None:
        raise JobError("account_not_found")
    ids = [UUID(i) for i in ctx.job.payload.get("asset_ids") or []]
    box = SecretBox(settings.secret_key.get_secret_value())
    try:
        # Locked photos with the session of the folder, only while it is open.
        async with locked.clients(ctx.db, box, ctx.immich_factory, settings, account) as clients:
            return await time_fix.fix(
                ctx.db,
                clients,
                account.id,
                ids,
                wait=bool(ctx.job.payload.get("wait")),
                on_progress=ctx.report,
            )
    except ImmichAuthError as exc:
        raise JobError("immich_invalid_api_key") from exc
    except ImmichPermissionError as exc:
        raise JobError("immich_missing_permissions") from exc
    except ImmichUnreachableError as exc:
        raise JobError("immich_unreachable") from exc


async def run_time_writes(ctx: JobContext) -> dict[str, Any]:
    """The dates of the photos of a camera written in Immich with the shift of its clock, or put
    back (`time_write`, D-322 3b): by a button of the Day, after a preview."""
    settings = ctx.settings
    if settings.immich_url is None or settings.secret_key is None:
        raise JobError("server_not_configured")
    account = await ctx.db.get(Account, ctx.job.account_id)
    if account is None:
        raise JobError("account_not_found")
    payload = ctx.job.payload
    box = SecretBox(settings.secret_key.get_secret_value())

    def clock(value: str | None) -> datetime | None:
        return datetime.fromisoformat(value) if value else None

    try:
        # Locked photos with the session of the folder, only while it is open.
        async with locked.clients(ctx.db, box, ctx.immich_factory, settings, account) as clients:
            if payload.get("action") == "write_fixed":
                return await time_write.write_fixed(
                    ctx.db,
                    clients,
                    account.id,
                    UUID(payload["batch_id"]),
                    UUID(payload["asset_id"]),
                )
            if payload.get("action") == "undo":
                return await time_write.undo(
                    ctx.db,
                    clients,
                    account.id,
                    [UUID(i) for i in payload.get("write_ids") or []],
                    on_progress=ctx.report,
                )
            return await time_write.write(
                ctx.db,
                clients,
                account.id,
                UUID(payload["batch_id"]),
                payload["camera"],
                clock(payload.get("valid_from")),
                clock(payload.get("valid_to")),
                on_progress=ctx.report,
            )
    except ImmichAuthError as exc:
        raise JobError("immich_invalid_api_key") from exc
    except ImmichPermissionError as exc:
        raise JobError("immich_missing_permissions") from exc
    except ImmichUnreachableError as exc:
        raise JobError("immich_unreachable") from exc


HANDLERS: dict[str, JobHandler] = {
    SYNC: run_sync,
    ROTATE: run_rotate,
    SIMILAR_HINTS: run_similar_hints,
    view_groups.JOB_KIND: run_view_groups,
    details.AFTER_LOCATION: run_after_location,
    time_fix.JOB_KIND: run_fix_times,
    time_write.JOB_KIND: run_time_writes,
}


class JobRunner:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        settings: Settings,
        immich_factory: ImmichClientFactory,
        handlers: dict[str, JobHandler] | None = None,
        update_transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._settings = settings
        self._immich_factory = immich_factory
        self._handlers = handlers or HANDLERS
        self._update_transport = update_transport
        # When the open locked folders are used next, to keep them open in Immich.
        self._keep_open_at = 0.0

    async def close_idle_locked(self) -> None:
        """Closes the locked folders left without a click or key press, and keeps the others
        open in Immich too (D-216)."""
        settings = self._settings
        if settings.secret_key is None or settings.immich_url is None:
            return
        box = SecretBox(settings.secret_key.get_secret_value())
        async with self._sessionmaker() as db:
            await locked.close_idle(db, box, self._immich_factory, settings)
            now = asyncio.get_running_loop().time()
            if now >= self._keep_open_at:
                await locked.keep_open(db, box, self._immich_factory, settings)
                self._keep_open_at = now + locked.KEEP_OPEN_EVERY.total_seconds()

    async def recover(self) -> None:
        """Jobs left running by a crashed or restarted process are queued again."""
        async with self._sessionmaker() as db:
            await db.execute(
                update(Job)
                .where(Job.status == "running", Job.kind.in_(self._handlers))
                .values(status="queued", started_at=None)
            )
            await db.commit()

    async def schedule_syncs(self) -> None:
        """Queues an automatic sync for every account whose last sync is older than the interval."""
        interval = self._settings.sync_interval_minutes
        if interval <= 0:
            return
        due = datetime.now(UTC) - timedelta(minutes=interval)
        async with self._sessionmaker() as db:
            accounts = await db.scalars(
                select(Account.id).where(or_(Account.synced_at.is_(None), Account.synced_at < due))
            )
            for account_id in list(accounts):
                await enqueue(db, SYNC, account_id, {"full": None})

    async def schedule_modules(self) -> None:
        """Feeds photos without a location to worker modules that run automatically.

        Only while a worker of the module is active (without one the queue would just grow) and
        the module is not paused.
        """
        modules = self._settings.auto_module_ids
        if not modules:
            return
        within = timedelta(minutes=self._settings.worker_active_minutes)
        async with self._sessionmaker() as db:
            workers = await worker_queue.active_workers(db, within)
            active = {module for worker in workers for module in worker.enabled_modules}
            paused = await worker_queue.paused_modules(db)
            # Comparisons run by themselves only on a GPU (`worker_queue.lease`).
            with_gpu = {
                module
                for worker in workers
                if worker_queue.has_gpu(worker)
                for module in worker.enabled_modules
            }
            for module_id in modules:
                if module_id == details.MODULE_ID:
                    if module_id in with_gpu and not worker_queue.is_paused(paused, module_id):
                        # It logs what it queued, and its pass gives room to the masks (D-273).
                        await details.auto_enqueue(db, self._settings)
                    continue
                if module_id in active and not worker_queue.is_paused(paused, module_id):
                    added = await worker_queue.auto_enqueue(db, module_id)
                    if added:
                        log.info("queued %d photos for %s", added, module_id)

    async def schedule_similar_hints(self) -> None:
        """A full pass of the similar-photos badge once a day per account; in between, a pass of
        the photos with new vectors, when there are any."""
        due = datetime.now(UTC) - SIMILAR_HINTS_FULL_EVERY
        async with self._sessionmaker() as db:
            accounts = list(await db.scalars(select(Account.id)))
            for account_id in accounts:
                last_full = await last_full_similar_hints(db, account_id, failed_too=True)
                if last_full is None or last_full < due:
                    await enqueue(db, SIMILAR_HINTS, account_id, {"full": True})
                elif await similar_hints.any_due(db, account_id):
                    await enqueue(db, SIMILAR_HINTS, account_id, {"full": False})

    async def schedule_view_groups(self) -> None:
        """Groups of photos of one view, when new photos or a rebuild are due
        (`view_groups.is_due`)."""
        async with self._sessionmaker() as db:
            accounts = list(await db.scalars(select(Account.id)))
            for account_id in accounts:
                if await view_groups.is_due(db, account_id):
                    await enqueue(db, view_groups.JOB_KIND, account_id, {})

    async def forget_old_workers(self) -> None:
        async with self._sessionmaker() as db:
            if forgotten := await worker_queue.forget_old_workers(db):
                log.info("forgot %d workers not seen for 30 days", forgotten)

    async def run_once(self, user: bool | None = None) -> bool:
        """Claims and runs the oldest queued job: of those the user waits for (`user`), of the
        others (False), or of all (None). Returns False when there is none."""
        async with self._sessionmaker() as db:
            among = [Job.status == "queued", Job.kind.in_(self._handlers)]
            if user is not None:
                waited = Job.priority >= worker_queue.PRIORITY_USER
                among.append(waited if user else ~waited)
            job = await db.scalar(
                select(Job)
                .where(*among)
                .order_by(Job.priority.desc(), Job.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if job is None:
                return False
            job.status = "running"
            job.started_at = datetime.now(UTC)
            await db.commit()
            await self._execute(db, job)
        return True

    async def _execute(self, db: AsyncSession, job: Job) -> None:
        async def report(progress: dict[str, Any]) -> None:
            async with self._sessionmaker() as progress_db:
                await progress_db.execute(
                    update(Job).where(Job.id == job.id).values(progress=progress)
                )
                await progress_db.commit()

        job_id, kind = job.id, job.kind
        handler = self._handlers.get(kind)
        result: dict[str, Any] = {"status": "done"}
        try:
            if handler is None:
                raise JobError("unknown_job_kind")
            ctx = JobContext(job, db, self._settings, self._immich_factory, report)
            result["progress"] = await handler(ctx)
        except JobError as exc:
            await db.rollback()
            result = {"status": "failed", "error": str(exc)}
        except Exception as exc:
            log.exception("job %s (%s) failed", job_id, kind)
            await db.rollback()
            result = {"status": "failed", "error": f"internal_error: {type(exc).__name__}"}
        # An explicit UPDATE: after a rollback the ORM object is expired.
        await db.execute(
            update(Job).where(Job.id == job_id).values(finished_at=datetime.now(UTC), **result)
        )
        await db.commit()

    async def check_updates(self) -> None:
        """Asks GitHub for a newer release twice a day, unless the check is off."""
        async with self._sessionmaker() as db:
            await updates.check_if_due(db, self._update_transport)

    async def remask(self) -> None:
        """Comparisons of details made with other masks than their accounts' now take the key
        where comparing them again would change nothing (`steward.masks`); the others are queued
        by the background pass of the module, within its room (D-273)."""
        if "details" not in self._settings.auto_module_ids:
            return
        async with self._sessionmaker() as db:
            await masks.requeue(db)

    async def back_up(self) -> None:
        """Writes the nightly backup of what the users decided, when its folder is there."""
        async with self._sessionmaker() as db:
            await backup.run_if_due(db, self._settings.backup_dir)

    async def run_user_jobs(self, stop: asyncio.Event) -> None:
        """Jobs the user waits for (a rotate of the chosen photos), one after the other in the
        order asked, beside the main loop: a long background job there (a full pass of the
        similar badge takes hours) does not hold them up. The main loop leaves them alone."""
        while not stop.is_set():
            try:
                if await self.run_once(user=True):
                    continue
            except Exception:
                log.exception("job runner iteration (user jobs) failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=IDLE_POLL_S)

    async def schedule(self) -> None:
        """What is due once a minute. Each step on its own: one that fails (logged) neither
        keeps the others from running nor brings them back every couple of seconds."""
        steps = (
            self.schedule_syncs,
            self.schedule_modules,
            self.schedule_similar_hints,
            self.schedule_view_groups,
            self.forget_old_workers,
            self.check_updates,
            self.remask,
            self.back_up,
            self.close_idle_locked,
        )
        for step in steps:
            try:
                await step()
            except Exception:
                log.exception("scheduled step %s failed", step.__name__)

    async def run_forever(self, stop: asyncio.Event) -> None:
        recovered = False
        next_schedule = 0.0
        loop = asyncio.get_running_loop()
        user_jobs: asyncio.Task[None] | None = None
        while not stop.is_set():
            try:
                if not recovered:
                    await self.recover()
                    recovered = True
                    # Only after the recovery: it queues again the jobs left running.
                    user_jobs = asyncio.create_task(self.run_user_jobs(stop))
                if loop.time() >= next_schedule:
                    await self.schedule()
                    next_schedule = loop.time() + SCHEDULE_EVERY_S
                if await self.run_once(user=False):
                    continue
            except Exception:
                log.exception("job runner iteration failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=IDLE_POLL_S)
        if user_jobs is not None:
            await user_jobs
