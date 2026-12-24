# SPDX-License-Identifier: AGPL-3.0-or-later
"""Taking locations away from photos in Immich, and putting them back (D-356).

Immich has no way to clear a location, but takes exactly (0, 0) for none and reads the photo
again: one with GPS in its file gets the location of the camera back, another is left without
(checked on Immich 3.4 and 4.0). So a photo whose camera recorded where it was cannot be left
without a location, and that rule itself tells the places of the camera from those set later,
which the API of Immich does not.

- "steward": the locations set in Steward give way to what was there before its first write.
- "not_camera": those set in Immich or anywhere else go too, whatever Steward knows of them.
"""

import asyncio
import uuid
from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import directions, embeddings, locations
from steward.errors import ApiError
from steward.immich import ImmichClient
from steward.immich.models import ImmichAsset
from steward.locations import BatchUndo, is_at, is_null_island, last_applied
from steward.models import Asset, LocationChange, LocationClear

What = Literal["steward", "not_camera"]
Point = tuple[float, float]


@dataclass
class Cleared:
    batch_id: UUID | None = None
    # Without a location now.
    emptied: int = 0
    # Back to the location of the camera, or the one before Steward's.
    restored: int = 0
    # Left as they were: not set in Steward, or recorded by the camera.
    kept: int = 0
    # Immich did not take the location away: it stays.
    failed: int = 0
    changed: list[Asset] = field(default_factory=list)


async def count(db: AsyncSession, assets: list[Asset]) -> tuple[int, int]:
    """Of the photos: those with a location, and those with one set in Steward."""
    located = [a for a in assets if a.latitude is not None and a.longitude is not None]
    last = await last_applied(db, [a.id for a in located])
    ours = [a for a in located if a.id in last and is_at(last[a.id], a.latitude, a.longitude)]
    return len(located), len(ours)


async def clear(
    db: AsyncSession,
    client: ImmichClient,
    account_id: UUID,
    assets: list[Asset],
    what: What,
    *,
    tag: str,
    day: date | None = None,
) -> Cleared:
    current = await locations._read_all(client, assets)
    written: dict[UUID, list[LocationChange]] = {}
    for change in await db.scalars(
        select(LocationChange)
        .where(
            LocationChange.asset_id.in_([a.id for a in assets]),
            LocationChange.status == "applied",
        )
        .order_by(LocationChange.created_at)
    ):
        written.setdefault(change.asset_id, []).append(change)

    result = Cleared()
    batch_id = uuid.uuid4()
    rows: dict[UUID, LocationClear] = {}
    by_id = {a.id: a for a in assets}
    # What each photo goes back to; None: whatever its file says.
    before: dict[UUID, Point | None] = {}
    for asset in assets:
        at = _point(current[asset.immich_id])
        if at is None:
            continue
        changes = written.get(asset.id, [])
        ours = bool(changes) and is_at(changes[-1], *at)
        if what == "steward" and not ours:
            result.kept += 1
            continue
        before[asset.id] = _before(changes) if what == "steward" else None
        rows[asset.id] = LocationClear(
            account_id=account_id,
            batch_id=batch_id,
            asset_id=asset.id,
            day=day,
            latitude=at[0],
            longitude=at[1],
            place_mark=asset.place_mark,
            change_ids=[str(c.id) for c in changes],
        )
    if not rows:
        return result
    back = {i: point for i, point in before.items() if point is not None}
    for i, point in back.items():
        rows[i].left_latitude, rows[i].left_longitude = point
    # Kept before anything is written: if the app stops half way, the undo still knows.
    db.add_all(rows.values())
    await db.commit()

    await locations._gather(
        [client.set_location(by_id[i].immich_id, *point) for i, point in back.items()]
    )
    left: dict[UUID, Point | None] = dict(back)
    emptying = [i for i in rows if i not in back]
    found = await _to_file(client, [by_id[i].immich_id for i in emptying])
    stuck: list[UUID] = []
    for i in emptying:
        if by_id[i].immich_id in found:
            left[i] = found[by_id[i].immich_id]
        else:
            stuck.append(i)
    # Never left at (0, 0): the location is put back.
    await locations._gather(
        [
            client.set_location(by_id[i].immich_id, rows[i].latitude, rows[i].longitude)
            for i in stuck
        ]
    )

    far: list[UUID] = []
    untag: list[UUID] = []
    for i, row in rows.items():
        asset, changes = by_id[i], written.get(i, [])
        after = left.get(i)
        same = after is not None and _near(after, (row.latitude, row.longitude))
        if i in stuck or same:
            # The same as before: recorded by the camera, unless Steward wrote it.
            if i in stuck or (changes and is_at(changes[-1], row.latitude, row.longitude)):
                result.failed += 1
            else:
                result.kept += 1
            await db.delete(row)
            continue
        if after is None:
            result.emptied += 1
        else:
            result.restored += 1
        row.left_latitude, row.left_longitude = after or (None, None)
        for change in changes:
            change.status = "cleared"
        if tag and any(c.tag_added for c in changes):
            row.untagged = True
            untag.append(asset.immich_id)
        if locations._set_local_location(asset, row.left_latitude, row.left_longitude):
            far.append(asset.id)
        asset.place_mark = None
        result.changed.append(asset)
    if untag:
        await locations._change_tags(client, tag, untag, add=False)
    if result.changed:
        result.batch_id = batch_id
        await directions.forget_many(db, far)
        await embeddings.refresh_located(db, account_id=account_id)
    await db.commit()
    return result


async def latest(
    db: AsyncSession, account_id: UUID, day: date
) -> tuple[UUID, datetime, int] | None:
    """The last clear of the day not undone: its batch, when, and how many photos."""
    at = func.max(LocationClear.created_at)
    row = (
        await db.execute(
            select(LocationClear.batch_id, at, func.count())
            .where(
                LocationClear.account_id == account_id,
                LocationClear.day == day,
                LocationClear.undone_at.is_(None),
            )
            .group_by(LocationClear.batch_id)
            .order_by(at.desc())
            .limit(1)
        )
    ).first()
    return (row[0], row[1], row[2]) if row is not None else None


async def batch_assets(db: AsyncSession, account_id: UUID, batch_id: UUID) -> list[Asset]:
    rows = await db.scalars(
        select(Asset)
        .join(LocationClear, LocationClear.asset_id == Asset.id)
        .where(
            LocationClear.batch_id == batch_id,
            LocationClear.undone_at.is_(None),
            Asset.account_id == account_id,
        )
    )
    return list(rows)


async def undo(
    db: AsyncSession, client: ImmichClient, account_id: UUID, batch_id: UUID, *, tag: str
) -> BatchUndo:
    """Puts back the locations of a batch, where nothing changed them since."""
    rows = (
        await db.execute(
            select(LocationClear, Asset)
            .join(Asset, Asset.id == LocationClear.asset_id)
            .where(
                LocationClear.batch_id == batch_id,
                LocationClear.undone_at.is_(None),
                Asset.account_id == account_id,
            )
            # A second undo of the batch at the same moment waits, then finds it undone.
            .with_for_update(of=LocationClear)
        )
    ).all()
    if not rows:
        raise ApiError(409, "location_nothing_to_undo")
    current = await locations._read_all(client, [asset for _, asset in rows])
    result = BatchUndo()
    done: list[tuple[LocationClear, Asset]] = []
    writes: list[Awaitable[None]] = []
    now = datetime.now(UTC)
    for row, asset in rows:
        # The batch is over either way: a photo placed since keeps its new location.
        row.undone_at = now
        at = _point(current[asset.immich_id])
        left = (
            (row.left_latitude, row.left_longitude)
            if row.left_latitude is not None and row.left_longitude is not None
            else None
        )
        if at != left and not (at and left and _near(at, left)):
            result.changed += 1
            continue
        done.append((row, asset))
        writes.append(client.set_location(asset.immich_id, row.latitude, row.longitude))
    await locations._gather(writes)
    retag = [asset.immich_id for row, asset in done if row.untagged]
    if tag and retag:
        await locations._change_tags(client, tag, retag, add=True)

    ids = [UUID(i) for row, _ in done for i in row.change_ids]
    for change in await db.scalars(
        select(LocationChange).where(LocationChange.id.in_(ids), LocationChange.status == "cleared")
    ):
        change.status = "applied"
    far: list[UUID] = []
    for row, asset in done:
        if locations._set_local_location(asset, row.latitude, row.longitude):
            far.append(asset.id)
        asset.place_mark = row.place_mark
        asset.review_status = "new"
    await directions.forget_many(db, far)
    result.undone = len(done)
    await embeddings.refresh_located(db, account_id=account_id)
    await db.commit()
    return result


async def _to_file(client: ImmichClient, ids: list[UUID]) -> dict[UUID, Point | None]:
    """Has Immich take the locations from the files again, through (0, 0); returns what each has
    then. One still at (0, 0) is missing: Immich read none of the rest for `CLEAR_ATTEMPTS`
    looks in a row (a day of photos takes it longer than one)."""
    if not ids:
        return {}
    await client.set_locations(ids, 0.0, 0.0)
    found: dict[UUID, Point | None] = {}
    waiting = list(ids)
    idle = 0
    while waiting and idle < locations.CLEAR_ATTEMPTS:
        await asyncio.sleep(locations.CLEAR_POLL_S)
        idle += 1
        for immich_id, item in (await locations._read_ids(client, waiting)).items():
            at = _point(item)
            if at is None or not is_null_island(*at):
                found[immich_id] = at
                idle = 0
        waiting = [i for i in waiting if i not in found]
    return found


def _before(changes: list[LocationChange]) -> Point | None:
    """The location before Steward's: before the last run of its writes, each over the other."""
    first = changes[-1]
    for change in reversed(changes[:-1]):
        if not is_at(change, first.prev_latitude, first.prev_longitude):
            break
        first = change
    if first.prev_latitude is None or first.prev_longitude is None:
        return None
    return first.prev_latitude, first.prev_longitude


def _point(item: ImmichAsset) -> Point | None:
    exif = item.exif_info
    if exif is None or exif.latitude is None or exif.longitude is None:
        return None
    return exif.latitude, exif.longitude


def _near(a: Point, b: Point) -> bool:
    return all(abs(x - y) < locations.SAME_POINT_DEGREES for x, y in zip(a, b, strict=True))
