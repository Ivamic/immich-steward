# SPDX-License-Identifier: AGPL-3.0-or-later
"""Writing the time of the photos in Immich with the shift of their camera clock (D-322, 3b).

A camera set to the zone at home on a journey, or a few minutes off, is lined up on the Day by a
shift of its clock (`steward.clocks`); until now the shift was used only inside Steward. Here,
by a button of the Day and after a preview, the date of each photo of the camera over a range of
its clock is written in Immich as the clock plus its shift, with the offset of the zone Immich
has for the photo (none for a photo without one): Immich then shows the time of the place.

The camera clock stays what Steward knows of the photo (`Asset.local_taken_at`); the shift
written is kept beside it (`Asset.written_shift_s`), so the Day lays the photo as before and a
shift changed later shows the photos to write again. Each write keeps what Immich had
(`TimeWrite`), and an undo puts it back unless the date was changed since. Only the account's
own photos (a partner's cannot be written), photos only, and not those whose date is marked
rough or was changed in Immich (`camera_clock.UNKNOWN`).
"""

import asyncio
import logging
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import camera_clock, clocks, locked, worker_queue
from steward.immich import ImmichClient, ImmichError
from steward.immich.models import ImmichAsset
from steward.models import Asset, Job, TimeWrite, utcnow
from steward.modules.time_neighbors import camera_value
from steward.time_fix import ATTEMPTS, MOST_OFFSET, POLL_S, date_text

JOB_KIND = "time_writes"
# Photos written a time.
AT_ONCE = 4
# Photos shown in the preview, as they are and as they will be.
SAMPLES = 5

log = logging.getLogger(__name__)


@dataclass
class Plan:
    """What a write would do: the photos to write with their shift, and those left out."""

    writes: list[tuple[Asset, int]] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)


async def plan(
    db: AsyncSession,
    account_id: UUID,
    camera: str,
    valid_from: datetime | None,
    valid_to: datetime | None,
) -> Plan:
    """The account's photos of the camera with their clock in the range, and the shift each
    would be written with."""
    known = await clocks.load(db, account_id, with_partners=False)
    query = select(Asset).where(
        Asset.account_id == account_id,
        clocks.camera_is(camera),
        Asset.is_trashed.is_(False),
        # The locked ones too while the folder is open: written with its session.
        locked.shown(),
    )
    if valid_from is not None:
        query = query.where(Asset.local_taken_at >= valid_from)
    if valid_to is not None:
        query = query.where(Asset.local_taken_at < valid_to)
    found = Plan()
    for asset in await db.scalars(query.order_by(Asset.local_taken_at, Asset.id)):
        if camera_value(asset.camera_make, asset.camera_model) != camera:
            continue
        shift_s = known.shift(account_id, camera, asset.local_taken_at).shift_s
        written = asset.written_shift_s or 0
        if asset.type != "IMAGE":
            found.skipped["videos"] += 1
        elif asset.date_mark is not None:
            found.skipped["rough"] += 1
        elif asset.clock_zone == camera_clock.UNKNOWN:
            found.skipped["changed"] += 1
        elif shift_s == written:
            found.skipped["written" if asset.written_shift_s else "no_shift"] += 1
        else:
            found.writes.append((asset, shift_s))
    return found


def target(asset: Asset, shift_s: int | None = None) -> datetime:
    """The time Immich is to show: the camera clock plus the shift written (or to write)."""
    shift = asset.written_shift_s if shift_s is None else shift_s
    return asset.local_taken_at + timedelta(seconds=shift or 0)


async def queue_write(
    db: AsyncSession,
    account_id: UUID,
    camera: str,
    valid_from: datetime | None,
    valid_to: datetime | None,
) -> UUID:
    """Queues the write; returns the id of its batch."""
    batch_id = uuid.uuid4()
    db.add(
        Job(
            kind=JOB_KIND,
            account_id=account_id,
            payload={
                "action": "write",
                "batch_id": str(batch_id),
                "camera": camera,
                "valid_from": valid_from.isoformat() if valid_from else None,
                "valid_to": valid_to.isoformat() if valid_to else None,
            },
            priority=worker_queue.PRIORITY_USER,
        )
    )
    await db.commit()
    return batch_id


# The date set right (D-335) is written for these: a date with a time of day to write.
FIXED_WRITTEN = ("exact", "hour", "day")
# The camera of a write of a date set right: none, it is no shift of a clock (the Day lists the
# writes of a camera).
NO_CAMERA = ""


def fixed_writable(asset: Asset) -> bool:
    """The date set right of this photo can be written in Immich."""
    return (
        asset.clock_zone == camera_clock.FIXED
        and asset.date_mark in FIXED_WRITTEN
        and asset.type == "IMAGE"
        and asset.local_taken_at != asset.immich_local_at
    )


async def queue_write_fixed(db: AsyncSession, account_id: UUID, asset_id: UUID) -> UUID:
    """Queues writing the date set right of a photo (D-335); returns the id of its batch."""
    batch_id = uuid.uuid4()
    db.add(
        Job(
            kind=JOB_KIND,
            account_id=account_id,
            payload={"action": "write_fixed", "batch_id": str(batch_id), "asset_id": str(asset_id)},
            priority=worker_queue.PRIORITY_USER,
        )
    )
    await db.commit()
    return batch_id


async def write_fixed(
    db: AsyncSession, clients: locked.Clients, account_id: UUID, batch_id: UUID, asset_id: UUID
) -> dict[str, int]:
    """Writes the date set right of the photo in Immich, as the date of the place."""
    result = {"total": 1, "written": 0, "changed": 0, "failed": 0}
    asset = await db.get(Asset, asset_id)
    if asset is None or asset.account_id != account_id or not fixed_writable(asset):
        result["changed"] = 1
        return result
    client = clients.of(asset)
    try:
        outcome = (
            "failed"
            if client is None
            else await _write_one(db, client, account_id, batch_id, asset, 0, fixed=True)
        )
    except ImmichError as exc:
        log.info("cannot write the date of %s: %s", asset.immich_id, exc)
        outcome = "failed"
    result[outcome] += 1
    await db.commit()
    return result


async def queue_undo(
    db: AsyncSession, account_id: UUID, batch_id: UUID | None, write_id: UUID | None = None
) -> int:
    """Queues putting back the dates of a batch (or of one photo); returns how many."""
    query = select(TimeWrite.id).where(
        TimeWrite.account_id == account_id, TimeWrite.undone_at.is_(None)
    )
    if write_id is not None:
        query = query.where(TimeWrite.id == write_id)
    else:
        query = query.where(TimeWrite.batch_id == batch_id)
    ids = [str(i) for i in await db.scalars(query)]
    if ids:
        db.add(
            Job(
                kind=JOB_KIND,
                account_id=account_id,
                payload={
                    "action": "undo",
                    "batch_id": str(batch_id) if batch_id else None,
                    "write_ids": ids,
                },
                priority=worker_queue.PRIORITY_USER,
            )
        )
        await db.commit()
    return len(ids)


async def latest(db: AsyncSession, account_id: UUID, camera: str) -> dict[str, Any] | None:
    """The last write of the camera: its batch, how many it wrote and how many are undone, and
    the job still working on it, if any."""
    job = await db.scalar(
        select(Job)
        .where(
            Job.kind == JOB_KIND,
            Job.account_id == account_id,
            Job.payload["camera"].as_string() == camera,
        )
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    last = await db.scalar(
        select(TimeWrite)
        .where(TimeWrite.account_id == account_id, TimeWrite.camera == camera)
        .order_by(TimeWrite.created_at.desc())
        .limit(1)
    )
    batch_id = (
        UUID(job.payload["batch_id"])
        if job is not None
        else last.batch_id
        if last is not None
        else None
    )
    if batch_id is None:
        return None
    rows = list(await db.scalars(select(TimeWrite).where(TimeWrite.batch_id == batch_id)))
    undo = await db.scalar(
        select(Job)
        .where(
            Job.kind == JOB_KIND,
            Job.account_id == account_id,
            Job.payload["batch_id"].as_string() == str(batch_id),
            Job.payload["action"].as_string() == "undo",
        )
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    working = next(
        (j for j in (undo, job) if j is not None and j.status in ("queued", "running")), None
    )
    # The last done to the batch: its undo, or its write.
    last_job = undo if undo is not None else job
    return {
        "batch_id": batch_id,
        "written": len(rows),
        "undone": sum(1 for r in rows if r.undone_at is not None),
        "working": working.payload.get("action") if working is not None else None,
        "progress": working.progress if working is not None else None,
        "action": last_job.payload.get("action") if last_job is not None else None,
        "result": last_job.progress if last_job is not None else None,
        "error": last_job.error if last_job is not None else None,
        "at": rows[0].created_at if rows else None,
    }


def _shown(item: ImmichAsset) -> datetime:
    return item.local_date_time.replace(tzinfo=None)


def _offset(item: ImmichAsset) -> timedelta | None:
    """The offset of the zone Immich has for the photo, None without a zone."""
    exif = item.exif_info
    if exif is None or exif.time_zone is None or exif.date_time_original is None:
        return None
    offset = _shown(item) - camera_clock.naive_utc(exif.date_time_original)
    if abs(offset) > MOST_OFFSET or offset.total_seconds() % (15 * 60):
        return None
    return offset


def _text(at: datetime, offset: timedelta | None) -> str:
    return date_text(at, offset) if offset is not None else at.isoformat(timespec="milliseconds")


def _as_known(item: ImmichAsset, asset: Asset) -> bool:
    """Immich has the date Steward knows of the photo: not changed there since the sync."""
    exif = item.exif_info
    if exif is None or exif.date_time_original is None:
        return False
    if asset.taken_at is not None and camera_clock.naive_utc(
        exif.date_time_original
    ) != camera_clock.naive_utc(asset.taken_at):
        return False
    return _shown(item) == asset.immich_local_at


async def _settle(client: ImmichClient, asset: Asset, shown: datetime) -> ImmichAsset:
    """The photo once Immich shows this time (or as it is after a while)."""
    item = await client.asset(asset.immich_id)
    for _ in range(ATTEMPTS):
        if _shown(item) == shown:
            break
        await asyncio.sleep(POLL_S)
        item = await client.asset(asset.immich_id)
    return item


async def write(
    db: AsyncSession,
    clients: locked.Clients,
    account_id: UUID,
    batch_id: UUID,
    camera: str,
    valid_from: datetime | None,
    valid_to: datetime | None,
    on_progress: Any = None,
) -> dict[str, int]:
    """Writes the dates of the photos of the plan; returns what it did."""
    found = await plan(db, account_id, camera, valid_from, valid_to)
    result = {"total": len(found.writes), "written": 0, "changed": 0, "failed": 0}
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(asset: Asset, shift_s: int) -> None:
        async with gate:
            client = clients.of(asset)
            try:
                outcome = (
                    "failed"
                    if client is None
                    else await _write_one(db, client, account_id, batch_id, asset, shift_s)
                )
            except ImmichError as exc:
                log.info("cannot write the time of %s: %s", asset.immich_id, exc)
                outcome = "failed"
        result[outcome] += 1
        if on_progress is not None:
            await on_progress(dict(result))

    await asyncio.gather(*(one(a, s) for a, s in found.writes))
    await db.commit()
    return result


async def _write_one(
    db: AsyncSession,
    client: ImmichClient,
    account_id: UUID,
    batch_id: UUID,
    asset: Asset,
    shift_s: int,
    fixed: bool = False,
) -> str:
    """Writes the clock plus the shift; `fixed`: the date set right, the photo staying so."""
    item = await client.asset(asset.immich_id)
    if not _as_known(item, asset):
        return "changed"
    offset = _offset(item)
    at = target(asset, shift_s)
    written = _text(at, offset)
    db.add(
        TimeWrite(
            account_id=account_id,
            batch_id=batch_id,
            asset_id=asset.id,
            camera=NO_CAMERA if fixed else camera_value(asset.camera_make, asset.camera_model),
            shift_s=shift_s,
            written=written,
            before=_text(_shown(item), offset),
            written_taken_at=(at - (offset or timedelta())).replace(tzinfo=UTC),
            before_shown=asset.immich_local_at,
            before_taken_at=asset.taken_at,
            before_time_zone=asset.time_zone,
            before_clock_zone=asset.clock_zone,
            before_shift_s=asset.written_shift_s,
        )
    )
    await client.set_date(asset.immich_id, written)
    item = await _settle(client, asset, at)
    exif = item.exif_info
    asset.immich_local_at = _shown(item)
    asset.taken_at = exif.date_time_original if exif else asset.taken_at
    asset.time_zone = exif.time_zone if exif else asset.time_zone
    if not fixed:
        # The offset written reads as a zone of the file: the clock stays the camera's.
        asset.clock_zone = camera_clock.WRITTEN
        asset.written_shift_s = shift_s
    return "written" if _shown(item) == at else "failed"


async def undo(
    db: AsyncSession,
    clients: locked.Clients,
    account_id: UUID,
    write_ids: list[UUID],
    on_progress: Any = None,
) -> dict[str, int]:
    """Puts back the dates these writes replaced, unless changed since; returns what it did.
    A locked photo of a closed folder fails and stays written, to be put back when it is open."""
    rows = list(
        await db.scalars(
            select(TimeWrite).where(
                TimeWrite.id.in_(write_ids),
                TimeWrite.account_id == account_id,
                TimeWrite.undone_at.is_(None),
            )
        )
    )
    assets = {
        a.id: a
        for a in await db.scalars(select(Asset).where(Asset.id.in_([r.asset_id for r in rows])))
    }
    result = {"total": len(rows), "undone": 0, "changed": 0, "failed": 0}
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(row: TimeWrite) -> None:
        async with gate:
            asset = assets.get(row.asset_id)
            client = clients.of(asset) if asset is not None else None
            try:
                if asset is None:
                    outcome = "changed"
                elif client is None:
                    outcome = "failed"
                else:
                    outcome = await _undo_one(client, row, asset)
            except ImmichError as exc:
                log.info("cannot undo the time of %s: %s", row.asset_id, exc)
                outcome = "failed"
        result[outcome] += 1
        if on_progress is not None:
            await on_progress(dict(result))

    await asyncio.gather(*(one(r) for r in rows))
    await db.commit()
    return result


async def _undo_one(client: ImmichClient, row: TimeWrite, asset: Asset) -> str:
    item = await client.asset(asset.immich_id)
    exif = item.exif_info
    if (
        exif is None
        or exif.date_time_original is None
        or camera_clock.naive_utc(exif.date_time_original)
        != camera_clock.naive_utc(row.written_taken_at)
    ):
        return "changed"
    await client.set_date(asset.immich_id, row.before)
    item = await _settle(client, asset, row.before_shown)
    exif = item.exif_info
    asset.immich_local_at = _shown(item)
    asset.taken_at = exif.date_time_original if exif else row.before_taken_at
    asset.time_zone = exif.time_zone if exif else row.before_time_zone
    # Put back with an offset, the date reads as one of the file: the clock stays the camera's,
    # unless the zone was the file's indeed.
    # A date set right stays so in Steward (D-335): only Immich has its date back.
    if asset.clock_zone != camera_clock.FIXED:
        asset.clock_zone = (
            row.before_clock_zone
            if row.before_clock_zone in (camera_clock.FILE, camera_clock.WRITTEN)
            else camera_clock.WRITTEN
        )
    asset.written_shift_s = row.before_shift_s
    row.undone_at = utcnow()
    return "undone" if _shown(item) == row.before_shown else "failed"


def preview(found: Plan) -> dict[str, Any]:
    """What the Day shows before the write."""
    days = Counter(target(a, s).date() for a, s in found.writes)
    return {
        "count": len(found.writes),
        "days": [{"day": d, "count": n} for d, n in sorted(days.items())],
        "samples": [
            {
                "asset_id": a.id,
                "file_name": a.original_file_name,
                "now": a.immich_local_at,
                "then": target(a, s),
            }
            for a, s in found.writes[:SAMPLES]
        ],
        "skipped": dict(found.skipped),
    }
