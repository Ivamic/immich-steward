# SPDX-License-Identifier: AGPL-3.0-or-later
"""The GPS tracks of an account (D-329): its devices, their files and points, and what the Day
takes of them: the way of a device over a day, the point of it at a time, and the shift of the
clock of a camera that lays its photos with a location on it (`fit`).

A track is the most private thing the app keeps: it stays with its account (partners do not see
it), goes into the backups, never into the logs. Nothing leaves the core: the files are read
here, without a worker and without the network.

The same file twice is refused (by its sha256); a device keeps one point a second, the first that
came: a newer export of a Timeline (it holds the whole history again) adds only what is new.
"""

import asyncio
import bisect
import hashlib
import statistics
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Integer, delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from steward import track_files
from steward.errors import ApiError
from steward.models import TrackDevice, TrackDeviceCamera, TrackFile, TrackPoint
from steward.modules.time_neighbors import distance_m

# A point of a way is offered between two of its points this far apart in time at most; past it
# the track breaks off (a tunnel, a phone in a pocket, the logger off).
MOST_GAP = timedelta(minutes=5)
# A longer break up to this, the track going on this near where it stopped, is a stay: a logger
# that writes only on the move, or put on pause at a table. The circle grows with it as ever.
STAY_MOST = timedelta(hours=1)
STAY_M = 50.0
# A time just before the first point of a run or after its last one still takes it, this near.
EDGE = timedelta(minutes=1)
# The circle around a point of a track: what the file said of it (at least this), and a walk
# over the time to the nearer of the two points it lies between.
LEAST_RADIUS_M = 15.0
WALK_M_S = 1.5
# Rows inserted at once (8 values each; PostgreSQL takes 32767 parameters a statement).
CHUNK = 3000
# The most points of a device the Day draws: a long day of a logger writing every second is
# tens of thousands; every n-th is kept, the ends of each run always.
DRAWN_MOST = 4000


# --- Loading files -------------------------------------------------------------------------------


@dataclass
class Loaded:
    """What a file (or a device of it) did."""

    name: str
    format: str
    # added | same_file (loaded before) | nothing_new (every point was there)
    status: str
    points: int = 0
    added: int = 0
    start_at: datetime | None = None
    end_at: datetime | None = None
    file_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    device_name: str | None = None
    # The device was made for it: the user names it, or joins it to another.
    device_new: bool = False
    # For same_file: where it was loaded.
    same_as: str | None = None


async def load_file(
    db: AsyncSession,
    account_id: uuid.UUID,
    name: str,
    data: bytes,
    device_id: uuid.UUID | None = None,
    device_name: str | None = None,
) -> list[Loaded]:
    """Reads a file (or a ZIP of them) into the tracks of the account: into the device given,
    a new one of the name given, or else the device the file is of by its sign (a new one when
    none is)."""
    chosen = await _device(db, account_id, device_id) if device_id is not None else None
    whole = hashlib.sha256(data).hexdigest()
    same = await _same(db, account_id, whole)
    if same is not None:
        return [same]
    parsed = await asyncio.to_thread(track_files.parse, name, data)
    if chosen is None and device_name:
        chosen = TrackDevice(
            account_id=account_id, name=device_name[:128], signs=[], confirmed=True
        )
        db.add(chosen)
        await db.flush()
    done: list[Loaded] = []
    for one in parsed:
        file_sha = hashlib.sha256(one.data).hexdigest()
        for part in one.parts:
            sha = file_sha if len(one.parts) == 1 else _hash(file_sha, part.sign or part.label)
            same = await _same(db, account_id, sha)
            if same is not None:
                done.append(same)
                continue
            label = one.name if len(one.parts) == 1 else f"{one.name} ({part.label})"
            done.append(
                await _store(db, account_id, label, one.format, sha, len(one.data), part, chosen)
            )
    await db.commit()
    return done


def _hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


async def _same(db: AsyncSession, account_id: uuid.UUID, sha: str) -> Loaded | None:
    row = (
        await db.execute(
            select(TrackFile, TrackDevice.name)
            .join(TrackDevice, TrackDevice.id == TrackFile.device_id)
            .where(TrackFile.account_id == account_id, TrackFile.sha256 == sha)
        )
    ).first()
    if row is None:
        return None
    found, device = row
    return Loaded(
        name=found.name,
        format=found.format,
        status="same_file",
        points=found.points,
        file_id=found.id,
        device_id=found.device_id,
        device_name=device,
        same_as=found.name,
    )


async def _device(db: AsyncSession, account_id: uuid.UUID, device_id: uuid.UUID) -> TrackDevice:
    found = await db.get(TrackDevice, device_id)
    if found is None or found.account_id != account_id:
        raise ApiError(404, "track_device_not_found")
    return found


async def _by_sign(db: AsyncSession, account_id: uuid.UUID, sign: str) -> TrackDevice | None:
    devices = await db.scalars(
        select(TrackDevice)
        .where(TrackDevice.account_id == account_id)
        .order_by(TrackDevice.created_at)
    )
    return next((d for d in devices if sign in (d.signs or [])), None)


async def _store(
    db: AsyncSession,
    account_id: uuid.UUID,
    name: str,
    format: str,
    sha: str,
    size: int,
    part: track_files.Part,
    chosen: TrackDevice | None,
) -> Loaded:
    device = chosen
    new = False
    if device is None and part.sign is not None:
        device = await _by_sign(db, account_id, part.sign)
    if device is None:
        device = TrackDevice(
            account_id=account_id,
            name=part.label[:128],
            signs=[part.sign] if part.sign else [],
            confirmed=False,
        )
        db.add(device)
        await db.flush()
        new = True
    elif part.sign and part.sign not in (device.signs or []):
        device.signs = [*(device.signs or []), part.sign]
    points = part.points
    stored = TrackFile(
        account_id=account_id,
        device_id=device.id,
        name=name[:255],
        format=format,
        sha256=sha,
        size=size,
        points=len(points),
        added=0,
        start_at=points[0].at,
        end_at=points[-1].at,
    )
    db.add(stored)
    await db.flush()
    added = await _insert(db, device.id, stored.id, points)
    loaded = Loaded(
        name=stored.name,
        format=format,
        status="added" if added else "nothing_new",
        points=len(points),
        added=added,
        start_at=stored.start_at,
        end_at=stored.end_at,
        device_id=device.id,
        device_name=device.name,
        device_new=new,
    )
    if added:
        stored.added = added
        loaded.file_id = stored.id
    else:
        # Every point was there already: the file is no new track, nothing of it is kept.
        await db.delete(stored)
        if new:
            await db.delete(device)
            loaded.device_id = None
    await db.flush()
    return loaded


async def _insert(
    db: AsyncSession, device_id: uuid.UUID, file_id: uuid.UUID, points: Sequence[track_files.Point]
) -> int:
    added = 0
    for start in range(0, len(points), CHUNK):
        rows = [
            {
                "device_id": device_id,
                "at": p.at,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "altitude": p.altitude,
                "accuracy": p.accuracy,
                "utc_offset_min": p.utc_offset_min,
                "file_id": file_id,
            }
            for p in points[start : start + CHUNK]
        ]
        result = await db.execute(
            insert(TrackPoint).values(rows).on_conflict_do_nothing().returning(TrackPoint.at)
        )
        added += len(result.all())
    return added


# --- Devices -------------------------------------------------------------------------------------


async def any_device(db: AsyncSession, account_id: uuid.UUID) -> bool:
    """Whether the account has loaded a track at all."""
    found = await db.scalar(
        select(TrackDevice.id).where(TrackDevice.account_id == account_id).limit(1)
    )
    return found is not None


@dataclass
class FileInfo:
    id: uuid.UUID
    name: str
    format: str
    points: int
    added: int
    start_at: datetime | None
    end_at: datetime | None
    created_at: datetime
    shift_s: int
    # The local dates of its points (`local_day`) that are still its own (a point the device had
    # at the same second stays with the file that brought it).
    first_day: date | None = None
    last_day: date | None = None
    days: int = 0


@dataclass
class DeviceInfo:
    id: uuid.UUID
    name: str
    confirmed: bool
    cameras: list[str]
    points: int
    start_at: datetime | None
    end_at: datetime | None
    files: list[FileInfo] = field(default_factory=list)


async def devices(db: AsyncSession, account_id: uuid.UUID) -> list[DeviceInfo]:
    """The devices of the account with their files, the newest file first."""
    rows = list(
        await db.scalars(
            select(TrackDevice)
            .where(TrackDevice.account_id == account_id)
            .order_by(TrackDevice.created_at)
        )
    )
    ids = [d.id for d in rows]
    if not ids:
        return []
    counts = {
        device_id: (n, first, last)
        for device_id, n, first, last in await db.execute(
            select(
                TrackPoint.device_id,
                func.count(),
                func.min(TrackPoint.at),
                func.max(TrackPoint.at),
            )
            .where(TrackPoint.device_id.in_(ids))
            .group_by(TrackPoint.device_id)
        )
    }
    # The cameras that went with it on any day.
    cameras: dict[uuid.UUID, list[str]] = defaultdict(list)
    for device_id, camera in await db.execute(
        select(TrackDeviceCamera.device_id, TrackDeviceCamera.camera)
        .where(TrackDeviceCamera.device_id.in_(ids))
        .group_by(TrackDeviceCamera.device_id, TrackDeviceCamera.camera)
        .order_by(func.min(TrackDeviceCamera.created_at))
    ):
        cameras[device_id].append(camera)
    on = local_day()
    spans = {
        file_id: (first, last, n)
        for file_id, first, last, n in await db.execute(
            select(TrackPoint.file_id, func.min(on), func.max(on), func.count(on.distinct()))
            .where(TrackPoint.device_id.in_(ids))
            .group_by(TrackPoint.file_id)
        )
    }
    files: dict[uuid.UUID, list[FileInfo]] = defaultdict(list)
    for f in await db.scalars(
        select(TrackFile).where(TrackFile.device_id.in_(ids)).order_by(TrackFile.created_at.desc())
    ):
        files[f.device_id].append(
            FileInfo(
                f.id,
                f.name,
                f.format,
                f.points,
                f.added,
                f.start_at,
                f.end_at,
                f.created_at,
                f.shift_s,
                *spans.get(f.id, (None, None, 0)),
            )
        )
    found: list[DeviceInfo] = []
    for device in rows:
        n, first, last = counts.get(device.id, (0, None, None))
        found.append(
            DeviceInfo(
                id=device.id,
                name=device.name,
                confirmed=device.confirmed,
                cameras=cameras[device.id],
                points=n,
                start_at=first,
                end_at=last,
                files=files[device.id],
            )
        )
    return found


async def change(
    db: AsyncSession,
    account_id: uuid.UUID,
    device_id: uuid.UUID,
    name: str | None = None,
) -> None:
    device = await _device(db, account_id, device_id)
    if name is not None:
        device.name = name[:128]
    device.confirmed = True
    await db.commit()


async def join(
    db: AsyncSession, account_id: uuid.UUID, device_id: uuid.UUID, into_id: uuid.UUID
) -> None:
    """The device becomes one with another: its points (those the other has not at the same
    second), files, signs and cameras go to it."""
    if device_id == into_id:
        raise ApiError(409, "track_device_same")
    device = await _device(db, account_id, device_id)
    into = await _device(db, account_id, into_id)
    await _move_points(db, TrackPoint.device_id == device.id, into.id)
    await db.execute(
        update(TrackFile).where(TrackFile.device_id == device.id).values(device_id=into.id)
    )
    into.signs = [
        *(into.signs or []),
        *(s for s in device.signs or [] if s not in (into.signs or [])),
    ]
    await db.execute(
        insert(TrackDeviceCamera)
        .from_select(
            ["device_id", "camera", "day", "created_at"],
            select(
                literal(into.id),
                TrackDeviceCamera.camera,
                TrackDeviceCamera.day,
                TrackDeviceCamera.created_at,
            ).where(TrackDeviceCamera.device_id == device.id),
        )
        .on_conflict_do_nothing()
    )
    into.confirmed = True
    await db.delete(device)
    await db.commit()


async def move_file(
    db: AsyncSession,
    account_id: uuid.UUID,
    file_id: uuid.UUID,
    into_id: uuid.UUID | None,
    new_name: str | None,
) -> uuid.UUID:
    """A file goes to another device (or a new one of the name given) with its points; the
    device it leaves is dropped when nothing is left of it. The device it went to."""
    stored = await db.get(TrackFile, file_id)
    if stored is None or stored.account_id != account_id:
        raise ApiError(404, "track_file_not_found")
    if into_id is not None:
        into = await _device(db, account_id, into_id)
    else:
        into = TrackDevice(
            account_id=account_id, name=(new_name or stored.name)[:128], signs=[], confirmed=True
        )
        db.add(into)
        await db.flush()
    left = stored.device_id
    if left == into.id:
        return into.id
    await _move_points(db, TrackPoint.file_id == stored.id, into.id)
    stored.device_id = into.id
    await db.flush()
    await _drop_if_empty(db, left)
    await db.commit()
    return into.id


async def _move_points(db: AsyncSession, which: ColumnElement[bool], into_id: uuid.UUID) -> None:
    """Copies the points to the device (but for a second it has already), then drops them where
    they were."""
    columns = select(
        literal(into_id, TrackPoint.device_id.type),
        TrackPoint.at,
        TrackPoint.latitude,
        TrackPoint.longitude,
        TrackPoint.altitude,
        TrackPoint.accuracy,
        TrackPoint.utc_offset_min,
        TrackPoint.file_id,
    ).where(which, TrackPoint.device_id != into_id)
    await db.execute(
        insert(TrackPoint)
        .from_select(
            [
                "device_id",
                "at",
                "latitude",
                "longitude",
                "altitude",
                "accuracy",
                "utc_offset_min",
                "file_id",
            ],
            columns,
        )
        .on_conflict_do_nothing()
    )
    await db.execute(delete(TrackPoint).where(which, TrackPoint.device_id != into_id))


async def _drop_if_empty(db: AsyncSession, device_id: uuid.UUID) -> None:
    files = await db.scalar(select(func.count()).where(TrackFile.device_id == device_id))
    if not files:
        await db.execute(delete(TrackDevice).where(TrackDevice.id == device_id))


# A shift beyond the GPS week rollover (1024 weeks, ≈ 19.6 years) is no mistake of a clock.
SHIFT_MOST = timedelta(weeks=1100)


async def shift_file(
    db: AsyncSession, account_id: uuid.UUID, file_id: uuid.UUID, shift_s: int
) -> int:
    """The time of a file's points shifted to `shift_s` from the time it came with (D-334): its
    points are moved by the change. A point landing on a second the device has from another file
    is dropped (that one stays). The points the file has now."""
    if abs(shift_s) > SHIFT_MOST.total_seconds():
        raise ApiError(422, "track_shift_too_far")
    stored = await db.get(TrackFile, file_id)
    if stored is None or stored.account_id != account_id:
        raise ApiError(404, "track_file_not_found")
    by = timedelta(seconds=shift_s - stored.shift_s)
    if not by:
        return stored.added
    rows = list(
        await db.execute(
            select(
                TrackPoint.at,
                TrackPoint.latitude,
                TrackPoint.longitude,
                TrackPoint.altitude,
                TrackPoint.accuracy,
                TrackPoint.utc_offset_min,
            )
            .where(TrackPoint.file_id == stored.id)
            .order_by(TrackPoint.at)
        )
    )
    await db.execute(delete(TrackPoint).where(TrackPoint.file_id == stored.id))
    points = [
        track_files.Point(at + by, lat, lon, alt, acc, off) for at, lat, lon, alt, acc, off in rows
    ]
    stored.added = await _insert(db, stored.device_id, stored.id, points)
    stored.shift_s = shift_s
    stored.start_at = stored.start_at + by if stored.start_at else None
    stored.end_at = stored.end_at + by if stored.end_at else None
    await db.commit()
    return stored.added


async def delete_file(db: AsyncSession, account_id: uuid.UUID, file_id: uuid.UUID) -> None:
    """The file and the points it added (those it came with that another file had already stay
    with that one); its device too, when it was the last."""
    stored = await db.get(TrackFile, file_id)
    if stored is None or stored.account_id != account_id:
        raise ApiError(404, "track_file_not_found")
    device_id = stored.device_id
    await db.delete(stored)
    await db.flush()
    await _drop_if_empty(db, device_id)
    await db.commit()


async def delete_device(db: AsyncSession, account_id: uuid.UUID, device_id: uuid.UUID) -> None:
    device = await _device(db, account_id, device_id)
    await db.delete(device)
    await db.commit()


async def link_camera(
    db: AsyncSession, account_id: uuid.UUID, device_id: uuid.UUID, camera: str, day: date
) -> None:
    """The camera went with the device on the day (only that day: another day, maybe not)."""
    await _device(db, account_id, device_id)
    await db.execute(
        insert(TrackDeviceCamera)
        .values(device_id=device_id, camera=camera, day=day, created_at=datetime.now(UTC))
        .on_conflict_do_nothing()
    )
    await db.commit()


async def unlink_camera(
    db: AsyncSession, account_id: uuid.UUID, device_id: uuid.UUID, camera: str, day: date
) -> None:
    await _device(db, account_id, device_id)
    await db.execute(
        delete(TrackDeviceCamera).where(
            TrackDeviceCamera.device_id == device_id,
            TrackDeviceCamera.camera == camera,
            TrackDeviceCamera.day == day,
        )
    )
    await db.commit()


# --- The days of a device -----------------------------------------------------------------------


def local_day() -> ColumnElement[date]:
    """The local date of a point: by the offset it tells (Google), else by its longitude."""
    offset = func.coalesce(
        TrackPoint.utc_offset_min, func.round(TrackPoint.longitude / 15).cast(Integer) * 60
    )
    local = func.timezone("UTC", TrackPoint.at) + func.make_interval(0, 0, 0, 0, 0, offset)
    return func.date(local)


@dataclass
class DeviceDay:
    day: date
    points: int
    start_at: datetime
    end_at: datetime
    # The cameras that went with the device that day.
    cameras: list[str] = field(default_factory=list)


async def days(db: AsyncSession, account_id: uuid.UUID, device_id: uuid.UUID) -> list[DeviceDay]:
    """The days the device has points on (local dates), the newest first."""
    await _device(db, account_id, device_id)
    on = local_day().label("day")
    found = {
        day: DeviceDay(day, n, first, last)
        for day, n, first, last in await db.execute(
            select(on, func.count(), func.min(TrackPoint.at), func.max(TrackPoint.at))
            .where(TrackPoint.device_id == device_id)
            .group_by(on)
        )
    }
    for link in await db.scalars(
        select(TrackDeviceCamera)
        .where(TrackDeviceCamera.device_id == device_id)
        .order_by(TrackDeviceCamera.camera)
    ):
        if link.day in found:
            found[link.day].cameras.append(link.camera)
    return [found[d] for d in sorted(found, reverse=True)]


# --- The way of a device over a time -------------------------------------------------------------


@dataclass
class WayPoint:
    at: datetime
    latitude: float
    longitude: float
    accuracy: float | None
    utc_offset_min: int | None = None


@dataclass
class WayFile:
    """A file the points of a way come from, with the shift of its time (D-334)."""

    id: uuid.UUID
    name: str
    shift_s: int


def goes_on(before: WayPoint, after: WayPoint) -> bool:
    """The track does not break off between two points next to each other."""
    gap = after.at - before.at
    return gap <= MOST_GAP or (
        gap <= STAY_MOST
        and distance_m(before.latitude, before.longitude, after.latitude, after.longitude) <= STAY_M
    )


@dataclass
class Way:
    """The points of a device over a time, in order, and the cameras that went with it, by
    the day (local date)."""

    device_id: uuid.UUID
    name: str
    links: dict[date, list[str]]
    points: list[WayPoint]
    files: list[WayFile] = field(default_factory=list)

    def cameras_on(self, day: date) -> list[str]:
        return self.links.get(day, [])

    def went_with(self, camera: str, day: date) -> bool:
        return camera in self.links.get(day, [])

    def runs(self) -> list[tuple[datetime, datetime]]:
        """The spans the track covers: its points `goes_on` from one to the next."""
        found: list[tuple[datetime, datetime]] = []
        last: WayPoint | None = None
        for point in self.points:
            if last is not None and goes_on(last, point):
                found[-1] = (found[-1][0], point.at)
            else:
                found.append((point.at, point.at))
            last = point
        return found

    def drawn(self, most: int = DRAWN_MOST) -> list[WayPoint]:
        """Every n-th point, to draw it: the ends of the runs (and of the breaks) always."""
        if len(self.points) <= most:
            return self.points
        step = len(self.points) / most
        keep = {round(i * step) for i in range(most)}
        for i in range(1, len(self.points)):
            if not goes_on(self.points[i - 1], self.points[i]):
                keep.update((i - 1, i))
        keep.add(len(self.points) - 1)
        return [self.points[i] for i in sorted(keep) if i < len(self.points)]


async def ways(
    db: AsyncSession, account_id: uuid.UUID, start: datetime, end: datetime
) -> list[Way]:
    """The ways of the devices of the account between two moments (UTC), a gap around them so
    that a time near an end still finds the point before or after it."""
    rows = list(
        await db.scalars(
            select(TrackDevice)
            .where(TrackDevice.account_id == account_id)
            .order_by(TrackDevice.created_at)
        )
    )
    if not rows:
        return []
    by_id = {d.id: d for d in rows}
    points: dict[uuid.UUID, list[WayPoint]] = defaultdict(list)
    file_ids: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for device_id, at, lat, lon, accuracy, offset, file_id in await db.execute(
        select(
            TrackPoint.device_id,
            TrackPoint.at,
            TrackPoint.latitude,
            TrackPoint.longitude,
            TrackPoint.accuracy,
            TrackPoint.utc_offset_min,
            TrackPoint.file_id,
        )
        .where(
            TrackPoint.device_id.in_(by_id),
            TrackPoint.at >= start - STAY_MOST,
            TrackPoint.at < end + STAY_MOST,
        )
        .order_by(TrackPoint.device_id, TrackPoint.at)
    ):
        points[device_id].append(WayPoint(at, lat, lon, accuracy, offset))
        file_ids[device_id].add(file_id)
    if not points:
        return []
    files: dict[uuid.UUID, list[WayFile]] = defaultdict(list)
    for stored in await db.scalars(
        select(TrackFile)
        .where(TrackFile.id.in_(set().union(*file_ids.values())))
        .order_by(TrackFile.start_at, TrackFile.name)
    ):
        files[stored.device_id].append(WayFile(stored.id, stored.name, stored.shift_s))
    links: dict[uuid.UUID, dict[date, list[str]]] = defaultdict(lambda: defaultdict(list))
    for link in await db.scalars(
        select(TrackDeviceCamera)
        .where(
            TrackDeviceCamera.device_id.in_(list(points)),
            # The local dates the moments may lie on.
            TrackDeviceCamera.day >= (start - timedelta(days=1)).date(),
            TrackDeviceCamera.day <= (end + timedelta(days=1)).date(),
        )
        .order_by(TrackDeviceCamera.camera)
    ):
        links[link.device_id][link.day].append(link.camera)
    return [
        Way(d.id, d.name, dict(links[d.id]), points[d.id], files[d.id])
        for d in rows
        if d.id in points
    ]


@dataclass
class Spot:
    """Where a device was at a time: between two of its points (or at one, near an end)."""

    latitude: float
    longitude: float
    radius_m: float
    # To the nearer of the points it lies between, in seconds.
    gap_s: float


class Line:
    """The points of a way, to find where it was at a time (`spot`) again and again."""

    def __init__(self, points: Sequence[WayPoint]) -> None:
        self.points = points
        self.times = [p.at for p in points]

    def spot(self, at: datetime) -> "Spot | None":
        return spot(self.points, at, self.times)


def spot(
    points: Sequence[WayPoint], at: datetime, times: Sequence[datetime] | None = None
) -> Spot | None:
    """The point of the way at a moment (UTC), between the points just before and after it when
    the way `goes_on` from one to the other; or at the first or last point of a run, `EDGE` from
    it."""
    if not points:
        return None
    i = bisect.bisect_right(times if times is not None else [p.at for p in points], at)
    before = points[i - 1] if i > 0 else None
    after = points[i] if i < len(points) else None
    if before is not None and after is not None and goes_on(before, after):
        span = (after.at - before.at).total_seconds()
        share = (at - before.at).total_seconds() / span if span > 0 else 0.0
        gap = min(at - before.at, after.at - at).total_seconds()
        return Spot(
            latitude=before.latitude + (after.latitude - before.latitude) * share,
            longitude=before.longitude + (after.longitude - before.longitude) * share,
            radius_m=max(_accuracy(before), _accuracy(after)) + WALK_M_S * gap,
            gap_s=gap,
        )
    near = min(
        (p for p in (before, after) if p is not None and abs(p.at - at) <= EDGE),
        key=lambda p: abs(p.at - at),
        default=None,
    )
    if near is None:
        return None
    gap = abs(near.at - at).total_seconds()
    return Spot(near.latitude, near.longitude, _accuracy(near) + WALK_M_S * gap, gap)


def _accuracy(point: WayPoint) -> float:
    return max(point.accuracy or 0.0, LEAST_RADIUS_M)


def offset_of(found: Iterable[Way]) -> tuple[int | None, bool]:
    """The offset of the local time from UTC the ways tell, in seconds: the middle one the files
    gave (Google), else roughly by the longitude (an hour each 15 degrees); and whether rough."""
    given = [p.utc_offset_min for w in found for p in w.points if p.utc_offset_min is not None]
    if given:
        return sorted(given)[len(given) // 2] * 60, False
    longitudes = [p.longitude for w in found for p in w.points]
    if not longitudes:
        return None, True
    return round(statistics.median(longitudes) / 15) * 3600, True


# --- The shift of a camera by a track (step 4 of D-329) ------------------------------------------

# Shifts tried: as far as the zones of the Earth go, a minute a step, then a second around the best.
FIT_MOST = timedelta(hours=14)
FIT_STEP = timedelta(minutes=1)
FIT_FINE = timedelta(seconds=5)
# The fewest photos with a location on the track a shift is told by.
FIT_LEAST = 2


@dataclass
class Anchor:
    """A photo of the camera with a location it did not get from a shift (D-328): the time it
    lies at without the shift of its camera (local time of the day), and where it is."""

    asset_id: uuid.UUID
    base: datetime
    latitude: float
    longitude: float


@dataclass
class Fit:
    shift_s: int
    # The photos that fell on the track with it, and their middle distance from it.
    anchors: int
    median_m: float
    # The middle distance of the best shift an hour or more off, for how clear this one is.
    next_m: float | None
    # Each photo: how far from its place it would be.
    distances: dict[uuid.UUID, float] = field(default_factory=dict)


def fit(anchors: Sequence[Anchor], points: Sequence[WayPoint], utc_offset_s: int) -> Fit | None:
    """The shift of the camera that lays its photos with a location nearest the track: of the
    shifts that put most of them on it (at least half as many as the best does, and at least
    `FIT_LEAST`), the one whose middle distance is the least. None without such a shift."""
    if len(anchors) < FIT_LEAST or not points:
        return None
    line = Line(points)
    offset = timedelta(seconds=utc_offset_s)
    tried: dict[int, tuple[float, dict[uuid.UUID, float]]] = {}

    def score(shift_s: int) -> tuple[float, dict[uuid.UUID, float]]:
        if shift_s not in tried:
            found: dict[uuid.UUID, float] = {}
            for anchor in anchors:
                at = (anchor.base + timedelta(seconds=shift_s) - offset).replace(tzinfo=UTC)
                where = line.spot(at)
                if where is not None:
                    found[anchor.asset_id] = distance_m(
                        anchor.latitude, anchor.longitude, where.latitude, where.longitude
                    )
            middle = statistics.median(found.values()) if found else float("inf")
            tried[shift_s] = (middle, found)
        return tried[shift_s]

    most = int(FIT_MOST.total_seconds())
    step = int(FIT_STEP.total_seconds())
    for shift_s in range(-most, most + 1, step):
        score(shift_s)
    covered = max(len(f) for _, f in tried.values())
    least = max(FIT_LEAST, (covered + 1) // 2)

    def best_of(shifts: Iterable[int]) -> int | None:
        fit_ones = [s for s in shifts if len(score(s)[1]) >= least]
        return min(fit_ones, key=lambda s: (score(s)[0], -len(score(s)[1]), abs(s)), default=None)

    coarse = best_of(list(tried))
    if coarse is None:
        return None
    fine = int(FIT_FINE.total_seconds())
    best = best_of(range(coarse - step, coarse + step + 1, fine))
    assert best is not None
    middle, distances = score(best)
    far = [m for s, (m, f) in tried.items() if abs(s - best) >= 3600 and len(f) >= least]
    return Fit(best, len(distances), middle, min(far) if far else None, distances)


# --- Backups -------------------------------------------------------------------------------------


async def export(db: AsyncSession, account_id: uuid.UUID) -> list[dict[str, object]]:
    """The devices of the account with their cameras, files and points, for a backup: a point
    is [seconds since 1970 (UTC), latitude, longitude, altitude, accuracy, offset minutes]."""
    found: list[dict[str, object]] = []
    for device in await db.scalars(
        select(TrackDevice)
        .where(TrackDevice.account_id == account_id)
        .order_by(TrackDevice.created_at)
    ):
        files = []
        for stored in await db.scalars(
            select(TrackFile).where(TrackFile.device_id == device.id).order_by(TrackFile.created_at)
        ):
            rows = await db.execute(
                select(
                    TrackPoint.at,
                    TrackPoint.latitude,
                    TrackPoint.longitude,
                    TrackPoint.altitude,
                    TrackPoint.accuracy,
                    TrackPoint.utc_offset_min,
                )
                .where(TrackPoint.file_id == stored.id)
                .order_by(TrackPoint.at)
            )
            files.append(
                {
                    "name": stored.name,
                    "format": stored.format,
                    "sha256": stored.sha256,
                    "size": stored.size,
                    "points": stored.points,
                    "shift_s": stored.shift_s,
                    "created_at": stored.created_at.isoformat(),
                    "rows": [
                        [int(at.timestamp()), lat, lon, alt, acc, off]
                        for at, lat, lon, alt, acc, off in rows
                    ],
                }
            )
        found.append(
            {
                "name": device.name,
                "signs": device.signs or [],
                "confirmed": device.confirmed,
                "created_at": device.created_at.isoformat(),
                "cameras": [
                    {"camera": link.camera, "day": link.day.isoformat()}
                    for link in await db.scalars(
                        select(TrackDeviceCamera)
                        .where(TrackDeviceCamera.device_id == device.id)
                        .order_by(TrackDeviceCamera.day, TrackDeviceCamera.camera)
                    )
                ],
                "files": files,
            }
        )
    return found


async def restore(
    db: AsyncSession,
    account_id: uuid.UUID,
    saved: list[dict[str, Any]],
    count: Callable[[str, str], None],
) -> None:
    """The devices and files of a backup that are not there: a file is there by its sha256 (its
    points stay as they are); a device, by its name."""
    for d in saved:
        device = await db.scalar(
            select(TrackDevice).where(
                TrackDevice.account_id == account_id, TrackDevice.name == d["name"]
            )
        )
        if device is None:
            device = TrackDevice(
                account_id=account_id,
                name=d["name"],
                signs=d.get("signs") or [],
                confirmed=d.get("confirmed", False),
                created_at=datetime.fromisoformat(d["created_at"]),
            )
            db.add(device)
            await db.flush()
        for link in d.get("cameras") or []:
            # A link of a day; one without (before the days) went with no day to give it.
            if not isinstance(link, dict) or not link.get("day"):
                continue
            await db.execute(
                insert(TrackDeviceCamera)
                .values(
                    device_id=device.id,
                    camera=link["camera"],
                    day=date.fromisoformat(link["day"]),
                    created_at=datetime.now(UTC),
                )
                .on_conflict_do_nothing()
            )
        for f in d.get("files") or []:
            there = await db.scalar(
                select(TrackFile.id).where(
                    TrackFile.account_id == account_id, TrackFile.sha256 == f["sha256"]
                )
            )
            if there is not None:
                count("track files", "present")
                continue
            points = [
                track_files.Point(datetime.fromtimestamp(r[0], UTC), r[1], r[2], r[3], r[4], r[5])
                for r in f.get("rows") or []
            ]
            stored = TrackFile(
                account_id=account_id,
                device_id=device.id,
                name=f["name"],
                format=f["format"],
                sha256=f["sha256"],
                size=f.get("size", 0),
                points=f.get("points", len(points)),
                added=0,
                # Its points are saved shifted already.
                shift_s=f.get("shift_s", 0),
                start_at=points[0].at if points else None,
                end_at=points[-1].at if points else None,
                created_at=datetime.fromisoformat(f["created_at"]),
            )
            db.add(stored)
            await db.flush()
            stored.added = await _insert(db, device.id, stored.id, points)
            count("track files", "added")
