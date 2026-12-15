# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keeping the time Immich shows on the camera clock when a location is written (D-322, 3a).

A photo without a zone of its own that gets a location is moved by Immich to the zone of the
place (`steward.camera_clock`): 19:34 becomes 21:34 in Rome. Writing its date with the offset of
that zone (19:34+02:00) puts it back, and Immich keeps it so when the location changes within
the zone (checked on a test library). The offset is the one Immich itself took for the place: the
time it shows less the clock, so the two never disagree on where a zone ends.

So after every location Steward writes or undoes, a job of the core (`JOB_KIND`) looks at the
photos once Immich has read them again, and writes the date of those it moved; the photos moved
before (located in Immich, or by Steward before 0.19) are fixed the same way from the list on the
Status page, by a button. It is a write the user asked for with the location (D-322, "3a
automatically"); nothing else is written, and a photo whose zone is in its file, or whose date
was changed in Immich (`camera_clock.UNKNOWN`), is left alone. The date is not written back on
an undo: without an offset Immich would move the photo again.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import camera_clock, locked, worker_queue
from steward.immich import ImmichClient, ImmichError
from steward.immich.models import ImmichAsset
from steward.models import Asset, Job

JOB_KIND = "fix_times"
# The zones whose photos Immich may move when their location changes: none of their own, or one
# Steward wrote for another place (`camera_clock.WRITTEN`).
MOVABLE = (
    camera_clock.NONE,
    camera_clock.GPS,
    camera_clock.SAME,
    camera_clock.WRITTEN,
)
# Waiting for Immich to read a photo again after its location changed: up to 10 s.
POLL_S = 0.5
ATTEMPTS = 20
# The zones of the Earth are within 14 hours of UTC, in quarters of an hour.
MOST_OFFSET = timedelta(hours=14)
# Photos looked at a time.
AT_ONCE = 4
# The list of the Status page shows this many.
LISTED = 50

log = logging.getLogger(__name__)


def movable(asset: Asset) -> bool:
    return asset.type == "IMAGE" and (asset.clock_zone is None or asset.clock_zone in MOVABLE)


async def queue(db: AsyncSession, assets: list[Asset]) -> None:
    """Queues the look at these photos, whose location was just written or undone, merged into
    the job of the account still waiting. A failure here leaves the location alone."""
    by_account: dict[UUID, list[str]] = {}
    for asset in assets:
        if movable(asset):
            by_account.setdefault(asset.account_id, []).append(str(asset.id))
    try:
        for account_id, ids in by_account.items():
            await _merge(db, account_id, ids, wait=True)
        await db.commit()
    except Exception:
        await db.rollback()
        log.exception("Could not queue the look at the times of the photos just located")


async def queue_moved(db: AsyncSession, account_id: UUID) -> int:
    """Queues the photos of the account Immich moved before (the button of the Status page).
    Returns how many."""
    ids = [str(i) for i in await db.scalars(select(Asset.id).where(*_moved(account_id)))]
    if ids:
        await _merge(db, account_id, ids, wait=False)
        await db.commit()
    return len(ids)


async def _merge(db: AsyncSession, account_id: UUID, ids: list[str], *, wait: bool) -> None:
    waiting = await db.scalar(
        select(Job)
        .where(Job.kind == JOB_KIND, Job.account_id == account_id, Job.status == "queued")
        .order_by(Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if waiting is not None:
        before = waiting.payload.get("asset_ids") or []
        waiting.payload = {
            **waiting.payload,
            "asset_ids": list(dict.fromkeys([*before, *ids])),
            "wait": bool(waiting.payload.get("wait")) or wait,
        }
        return
    db.add(
        Job(
            kind=JOB_KIND,
            account_id=account_id,
            payload={"asset_ids": list(dict.fromkeys(ids)), "wait": wait},
            priority=worker_queue.PRIORITY_USER,
        )
    )


def _moved(account_id: UUID) -> tuple[Any, ...]:
    return (
        Asset.account_id == account_id,
        Asset.clock_zone == camera_clock.GPS,
        Asset.type == "IMAGE",
        Asset.is_trashed.is_(False),
        # The locked ones too while the folder is open: written with its session.
        locked.shown(),
    )


async def moved(db: AsyncSession, account_id: UUID) -> tuple[int, list[Asset]]:
    """The photos of the account Immich shows moved from their camera clock: how many, and the
    latest of them."""
    count = await db.scalar(select(func.count()).select_from(Asset).where(*_moved(account_id)))
    latest = list(
        await db.scalars(
            select(Asset)
            .where(*_moved(account_id))
            .order_by(Asset.local_taken_at.desc())
            .limit(LISTED)
        )
    )
    return count or 0, latest


def offset_text(offset: timedelta) -> str:
    minutes = round(offset.total_seconds() / 60)
    sign = "+" if minutes >= 0 else "-"
    return f"{sign}{abs(minutes) // 60:02}:{abs(minutes) % 60:02}"


def date_text(clock: datetime, offset: timedelta) -> str:
    """The date for Immich: the clock with the offset of the zone, as in
    "2023-04-22T19:34:43.500+02:00"."""
    return clock.isoformat(timespec="milliseconds") + offset_text(offset)


async def fix(
    db: AsyncSession,
    clients: locked.Clients,
    account_id: UUID,
    asset_ids: list[UUID],
    *,
    wait: bool,
    on_progress: Any = None,
) -> dict[str, int]:
    """Writes the date of the photos Immich moved from their camera clock (`wait`: once Immich
    has read them again after a location changed). Returns what it did; a locked photo of a
    closed folder fails, and stays among the moved ones for when it is open."""
    assets = [
        a
        for a in await db.scalars(
            select(Asset).where(Asset.id.in_(asset_ids), Asset.account_id == account_id)
        )
        if movable(a)
    ]
    result = {"total": len(assets), "fixed": 0, "unchanged": 0, "failed": 0}
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(asset: Asset) -> None:
        async with gate:
            client = clients.of(asset)
            try:
                outcome = "failed" if client is None else await _fix_one(client, asset, wait=wait)
            except ImmichError as exc:
                log.info("cannot fix the time of %s: %s", asset.immich_id, exc)
                outcome = "failed"
        result[outcome] += 1
        if on_progress is not None:
            await on_progress(dict(result))

    await asyncio.gather(*(one(a) for a in assets))
    await db.commit()
    return result


def _clock(asset: Asset) -> datetime:
    """The time Immich is to show: the camera clock, plus the shift of the clock Steward wrote
    (D-322, 3b)."""
    return asset.local_taken_at + timedelta(seconds=asset.written_shift_s or 0)


async def _fix_one(client: ImmichClient, asset: Asset, *, wait: bool) -> str:
    clock = _clock(asset)
    item = await client.asset(asset.immich_id)
    for _ in range(ATTEMPTS if wait else 0):
        if _moved_from(item, asset) is not None or _settled(item, asset):
            break
        await asyncio.sleep(POLL_S)
        item = await client.asset(asset.immich_id)
    offset = _moved_from(item, asset)
    if offset is None:
        return "unchanged"
    await client.set_date(asset.immich_id, date_text(clock, offset))
    for _ in range(ATTEMPTS):
        await asyncio.sleep(POLL_S)
        item = await client.asset(asset.immich_id)
        if _shown(item) == clock:
            break
    if _shown(item) != clock:
        return "failed"
    exif = item.exif_info
    asset.immich_local_at = clock
    asset.taken_at = exif.date_time_original if exif else asset.taken_at
    asset.time_zone = exif.time_zone if exif else asset.time_zone
    asset.clock_zone = camera_clock.WRITTEN
    return "fixed"


def _shown(item: ImmichAsset) -> datetime:
    return item.local_date_time.replace(tzinfo=None)


def _moved_from(item: ImmichAsset, asset: Asset) -> timedelta | None:
    """The offset of the zone Immich moved the photo to from its camera clock; None when it
    shows the clock, or its date is not one Steward knows (changed in Immich: never written
    over)."""
    exif = item.exif_info
    clock = _clock(asset)
    if exif is None or exif.date_time_original is None or exif.time_zone is None:
        return None
    if _shown(item) == clock or camera_clock.kind(
        exif.time_zone, _shown(item), exif.date_time_original
    ) in (camera_clock.FILE, camera_clock.SAME):
        return None
    taken = camera_clock.naive_utc(exif.date_time_original)
    # The clock taken for UTC (no zone of its own), or the moment Steward wrote before.
    known = taken == clock or (
        asset.clock_zone == camera_clock.WRITTEN
        and asset.taken_at is not None
        and taken == camera_clock.naive_utc(asset.taken_at)
    )
    offset = _shown(item) - taken
    if not known or abs(offset) > MOST_OFFSET or offset.total_seconds() % (15 * 60):
        return None
    return offset


def _settled(item: ImmichAsset, asset: Asset) -> bool:
    """Immich has read the photo again: its location is the one Steward wrote, and it has a zone
    for it (or none, without a location)."""
    exif = item.exif_info
    if exif is None:
        return False
    if asset.latitude is None:
        return exif.latitude is None
    return (
        exif.latitude is not None
        and abs(exif.latitude - asset.latitude) < 1e-7
        and exif.time_zone is not None
    )
