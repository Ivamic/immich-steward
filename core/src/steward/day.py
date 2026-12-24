# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Day on the map (D-319): the photos of all the cameras of one day, laid on one time.

A day is taken with the evening before and the morning after (`OVERLAP`): nights go on from the
evening (`_dev/34-day-on-map.md`, 4c: nine night photos in ten had one of the same camera within
the hour before). The time of a photo is the clock of its camera plus the shift the account set
for it (`steward.clocks`). The photos with a location lay the way of the day; a photo without one
gets a point on that way by its time, as "Nearby in time" gives it, but with every camera lined up.

Also here, from what the measure found:
- copies of one file with the time moved by whole hours (or not at all) are one photo: the copy
  with a location stands for them (1.5 thousand photos of a real library had such a copy);
- a camera without a shift on the day, with one on a day near it, is offered that shift, with a
  word if the camera took nothing for days before (a camera left on a shelf loses its time);
- the clock of a camera set back within the day shows as the file numbers going on while the time
  goes back: offered as a place to cut the period, unless the same step repeats (mixed copies).

Nothing is saved here: the shifts are set through `steward.clocks`, the places as always.
"""

import itertools
import re
import statistics
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from steward import camera_clock, clocks, locations, locked, partners, place_marks, tracks
from steward.clocks import Clocks, Period
from steward.dates import OF_THE_DAY, is_fixed, is_timed, timed
from steward.errors import ApiError
from steward.models import Asset, DayWayCamera, TrackDevice, TrackDeviceCamera
from steward.modules.time_neighbors import (
    BASE_RADIUS_M,
    MAX_RADIUS_M,
    MAX_SPEED_M_S,
    SPEED_M_S,
    camera_label,
    camera_value,
    distance_m,
    is_scanner,
)

OVERLAP = timedelta(hours=3)
# The most photos a day gives (the overlap included).
MOST = 3000
# Copies of one file: the same time (within this), or whole hours apart, up to COPY_MOST.
COPY_SLACK = timedelta(minutes=2)
COPY_MOST = timedelta(hours=14)
# A point on the way is offered up to this far in time from a photo with a location.
MOST_GAP = timedelta(hours=6)
# A shift of a day this near is offered for a day without one.
CARRY_DAYS = 30
# A camera that took nothing for longer than this before the day (after it, for a shift of a
# later day) may have lost its time in between: the shift is offered with a word of it.
IDLE_DAYS = 2
# A journey is looked for this far around the day.
TRIP_MOST = 120
# The file numbers go on, the time goes back more than this: the clock was set back.
STEP_BACK = timedelta(minutes=2)
SAME_STEP = timedelta(minutes=3)
# What put a location set on the way of the day ("Set here" on the Day), in its history; and
# one set on a track by the Day (D-329).
WAY_SOURCE = "day_way"
TRACK_SOURCE = "day_track"
# Places that follow from the shifts of the clocks: no reference for the way, nor for a shift.
FROM_SHIFTS = (WAY_SOURCE, TRACK_SOURCE)
# The tracks are looked up this far around the day: its zone is not known before them.
TRACK_SLACK = timedelta(hours=14)
# A photo set on the way, its point on the way this far off now (the clocks changed since):
# offered to set again.
MOVED_M = 25.0

DATED_NAME = re.compile(r"(19|20)\d{6}[_-]?\d{6}")
NUMBERED = re.compile(r"^(\D*?)(\d{3,})")


def file_key(name: str) -> tuple[str, int | None]:
    """The file a photo is of: its letters and first number ("IMG_0393_.jpg", "IMG_0393.JPG" ->
    ("img_", 393)), whatever comes after them; a name that is a date and time has no sequence."""
    base = name.rsplit(".", 1)[0].lower()
    if DATED_NAME.search(base):
        return base, None
    found = NUMBERED.match(base)
    if found is None:
        return base, None
    return found.group(1), int(found.group(2))


@dataclass
class DayPhoto:
    asset_id: uuid.UUID
    account_id: uuid.UUID
    camera: str
    file_name: str
    type: str
    # What the clock of the camera showed, and the time it is laid on (the clock plus the shift).
    clock: datetime
    time: datetime
    shift_s: int
    period_id: uuid.UUID | None
    # A partner's camera: the shift its owner set, where the account set another one.
    owner_shift_s: int | None
    latitude: float | None
    longitude: float | None
    # Where the location comes from: "camera" (as recorded), "steward" (written by this app),
    # None without one; and what put it there for "steward" (manual, or the id of a module).
    place: str | None
    place_source: str | None
    version: str | None
    # The evening before or the morning after, not the day itself.
    overlap: bool
    # Other copies of the same file, laid on it (`file_key`).
    copies: list[uuid.UUID] = field(default_factory=list)
    # The photo itself, for its tile.
    asset: Asset | None = None
    # How precise the location is (`place_marks`), None when exact or without one.
    place_mark: str | None = None
    # Laid by its moment (`camera_clock.moment`), not by its clock.
    timed: bool = False
    # Its date set right by the user (D-335): no clock, no shift.
    fixed: bool = False
    # Set on the way or a track of the Day: the shift of its clock then (D-337); None when not
    # known (set before it was kept, or not on the Day).
    set_shift_s: int | None = None

    @property
    def located(self) -> bool:
        return self.latitude is not None and self.longitude is not None


@dataclass
class Suggestion:
    """A point on the way of the day for a photo without a location."""

    asset_id: uuid.UUID
    latitude: float
    longitude: float
    radius_m: float
    before: uuid.UUID | None
    after: uuid.UUID | None
    # To the nearer of the two, in seconds.
    gap_s: float
    # On the track of this device (D-329), not between the photos.
    track_id: uuid.UUID | None = None


@dataclass
class DayTrack:
    """The way of a track device over the day, on the time of the day."""

    way: tracks.Way
    # The cameras of the account that went with it that day.
    cameras: list[str]
    # Of the others, those whose photos with a location lie on it already: they seem to have.
    likely: list[str] = field(default_factory=list)


@dataclass
class DayWay:
    """The way of a camera over the day (D-336): through its photos with a location of their own
    (the account's camera, or a partner's)."""

    owner_id: uuid.UUID
    camera: str
    # The account's own cameras that went along it that day: their photos without a location
    # are set on it.
    cameras: list[str]
    # Of the others, those whose photos with a location lie on it already: they seem to have.
    likely: list[str] = field(default_factory=list)


# The ways each camera of the account went along on the day besides its own (D-336):
# (owner, camera) -> the (owner, camera) of the ways.
Along = dict[clocks.Key, set[clocks.Key]]


@dataclass(frozen=True)
class Member:
    """Who was somewhere on the day (D-337): a camera (the account's or a partner's) or a track
    device of the account."""

    owner_id: uuid.UUID | None = None
    camera: str | None = None
    device_id: uuid.UUID | None = None

    @staticmethod
    def of_camera(owner_id: uuid.UUID, camera: str) -> "Member":
        return Member(owner_id=owner_id, camera=camera)

    @staticmethod
    def of_track(device_id: uuid.UUID) -> "Member":
        return Member(device_id=device_id)


@dataclass
class Together:
    """Two that seem to have been together: the photos with a location of the camera lie on the
    way (or the track) of the other."""

    camera: str
    other: Member


@dataclass
class Moved:
    """A photo set on the way of the day whose point on the way is elsewhere now: the clocks
    changed since (D-328). Where it would go, and how far that is from where it is."""

    asset_id: uuid.UUID
    latitude: float
    longitude: float
    radius_m: float
    distance_m: float
    # On the track of this device now (D-329), not on the way of the photos.
    track_id: uuid.UUID | None = None


@dataclass
class Carry:
    """The shift of a day near this one, offered for a camera without one on this day."""

    period: Period
    days: int
    # The camera took nothing for this many days between that day and this one (None: it did,
    # within `IDLE_DAYS`): its clock may have been reset in between.
    idle_days: int | None = None


@dataclass
class Cut:
    """Where the clock of a camera seems to have been set back: between two photos."""

    owner_id: uuid.UUID
    camera: str
    before: uuid.UUID
    after: uuid.UUID
    step_s: float


@dataclass
class DayCamera:
    # Whose camera (the same model of a partner is another one).
    owner_id: uuid.UUID
    camera: str
    label: str
    photos: int
    located: int
    # The periods with a shift its photos of the day fall in (the account's own, or for a
    # partner's camera without them, those its owner set), and one offered.
    periods: list[Period]
    carry: Carry | None
    # A partner's camera the account set another shift for than its owner did, on this day.
    differs: bool = False
    # Hidden on the Day: its photos are left out of the day (the way, the points offered); the
    # camera itself is still listed.
    hidden: bool = False
    # Every photo of it on the day is laid by its moment: its zone is in its files (D-322).
    timed: bool = False


@dataclass
class Day:
    day: date
    start: datetime
    end: datetime
    photos: list[DayPhoto]
    cameras: list[DayCamera]
    suggestions: list[Suggestion]
    cuts: list[Cut]
    partner_names: dict[uuid.UUID, str]
    # How far the time of the day is from UTC, in seconds, as the photos with a zone of the day
    # tell it (most phones); None without one: then the longitude tells it roughly.
    utc_offset_s: int | None = None
    # The days next to it with photos, and with photos without a location (by the clocks).
    previous: date | None = None
    next: date | None = None
    previous_unlocated: date | None = None
    next_unlocated: date | None = None
    # Photos whose date the user marked right only to the day (D-320): of the day, at no time of
    # it; and how many more have their date marked wrong or rough (month, year), left out.
    rough: list[DayPhoto] = field(default_factory=list)
    undated: int = 0
    # The first and the last day with photos at all: how far a calendar goes.
    first: date | None = None
    last: date | None = None
    # The photos set on the way that the way has left behind (`left_behind`).
    moved: list[Moved] = field(default_factory=list)
    # The photos with a location that a track they went with puts elsewhere (`track_over`).
    over: list[Moved] = field(default_factory=list)
    # The tracks of the account over the day (D-329), and the offset from UTC they are laid on
    # the time of the day with: `utc_offset_s`, else what the tracks tell (`tracks.offset_of`;
    # `track_offset_rough`: only by the longitude).
    tracks: list[DayTrack] = field(default_factory=list)
    # The ways of the cameras over the day, with the cameras that went along them (D-336).
    ways: list[DayWay] = field(default_factory=list)
    # Those that were together that day (D-337): a photo of a camera of a group is set on the
    # ways and tracks of the group; and the pairs that seem to have been, not in one group yet.
    groups: list[list[Member]] = field(default_factory=list)
    together: list[Together] = field(default_factory=list)
    track_offset_s: int | None = None
    track_offset_rough: bool = False


def _has_day() -> ColumnElement[bool]:
    return or_(timed(), Asset.date_mark.in_(OF_THE_DAY))


def _shown(account_id: uuid.UUID, with_partners: bool) -> list[ColumnElement[bool]]:
    return [
        partners.readable(account_id, with_partners),
        # A partner's photo without a location tells nothing here: it cannot be placed, and
        # it is no reference for the others. Only noise on the Day, left out.
        or_(Asset.account_id == account_id, Asset.latitude.is_not(None)),
        Asset.is_trashed.is_(False),
        # The archive too, and the locked folder while it is open: a locked photo is a photo of
        # the day as any other, only kept from the eyes of others.
        locked.shown(),
        # Videos too: a clip is a moment of the day as a photo is.
        Asset.type.in_(("IMAGE", "VIDEO")),
    ]


async def load(
    db: AsyncSession,
    account_id: uuid.UUID,
    day: date,
    with_partners: bool = True,
    trying: dict[clocks.Key, int] | None = None,
    hidden: set[clocks.Key] | None = None,
    trying_from: datetime | None = None,
) -> Day:
    """The day; `trying`: shifts being tried on cameras, (owner, camera) -> seconds, over the
    day and its overlap, or from `trying_from` of their clock on (not set: the Day shows how
    the photos would lie); `hidden`: cameras left out, the user works with the others."""
    start = datetime.combine(day, time()) - OVERLAP
    end = datetime.combine(day + timedelta(days=1), time()) + OVERLAP
    known = await clocks.load(db, account_id, with_partners)
    for (owner_id, camera), shift_s in (trying or {}).items():
        moved = timedelta(seconds=shift_s)
        since = start - moved if trying_from is None else max(start - moved, trying_from)
        known.trying(owner_id, camera, shift_s, since, end - moved)
    rows = (
        await db.scalars(
            select(Asset)
            .where(
                *_shown(account_id, with_partners),
                # A photo with its moment known lies by it: maybe hours from its clock.
                clocks.reaching(
                    known, start - camera_clock.ZONE_SLACK, end + camera_clock.ZONE_SLACK
                ),
            )
            .order_by(Asset.local_taken_at, Asset.id)
            .limit(MOST)
        )
    ).all()
    assets = [a for a in rows if not is_scanner(a.camera_make, a.camera_model)]
    offsets = _offsets(assets)
    places = await _places(db, [a for a in assets if a.latitude is not None])
    day_start = datetime.combine(day, time())
    day_end = day_start + timedelta(days=1)
    photos: list[DayPhoto] = []
    rough: list[DayPhoto] = []
    undated = 0
    for asset in assets:
        camera = camera_value(asset.camera_make, asset.camera_model)
        shift = known.shift(asset.account_id, camera, asset.local_taken_at, asset.clock_zone)
        when = camera_clock.moment(asset.clock_zone, asset.taken_at)
        laid = camera_clock.lay(asset.local_taken_at, when, shift.shift_s, offsets)
        if not start <= laid < end:
            continue
        if not is_timed(asset.date_mark) and not day_start <= laid < day_end:
            continue
        if not is_timed(asset.date_mark) and asset.date_mark not in OF_THE_DAY:
            undated += 1
            continue
        located = asset.latitude is not None and asset.longitude is not None
        source = places.get(asset.id)
        (photos if is_timed(asset.date_mark) else rough).append(
            DayPhoto(
                asset_id=asset.id,
                account_id=asset.account_id,
                camera=camera,
                file_name=asset.original_file_name,
                type=asset.type,
                clock=asset.local_taken_at,
                time=laid,
                shift_s=shift.shift_s,
                period_id=shift.period.id if shift.period else None,
                owner_shift_s=shift.owner_shift_s,
                latitude=asset.latitude if located else None,
                longitude=asset.longitude if located else None,
                place=None if not located else "steward" if source else "camera",
                place_source=source[0] if source else None,
                set_shift_s=source[1] if source else None,
                version=asset.thumbhash,
                place_mark=asset.place_mark if located else None,
                overlap=not day_start <= laid < day_end,
                asset=asset,
                timed=when is not None,
                fixed=is_fixed(asset),
            )
        )
    photos = merge_copies(photos)
    photos.sort(key=lambda p: (p.time, str(p.asset_id)))
    names = await partners.names(db, {p.account_id for p in photos if p.account_id != account_id})
    cameras = await _cameras(db, photos, known)
    for listed in cameras:
        listed.hidden = (listed.owner_id, listed.camera) in (hidden or set())
    shown = [p for p in photos if (p.account_id, p.camera) not in (hidden or set())]
    ways = await tracks.ways(
        db,
        account_id,
        (start - TRACK_SLACK).replace(tzinfo=UTC),
        (end + TRACK_SLACK).replace(tzinfo=UTC),
    )
    offset_s, rough_offset = offsets.get(day), False
    if offset_s is None and ways:
        offset_s, rough_offset = tracks.offset_of(ways)
    on_track = _on_track(ways, offset_s, account_id)
    along = await went_along(db, account_id, day)
    result = Day(
        day=day,
        start=start,
        end=end,
        photos=shown,
        cameras=cameras,
        suggestions=suggest(shown, on_track, along),
        cuts=cuts(shown),
        partner_names=names,
        utc_offset_s=offsets.get(day),
        rough=rough,
        undated=undated,
        moved=left_behind(shown, account_id, on_track, along),
        over=track_over(shown, on_track),
        tracks=[
            DayTrack(w, w.cameras_on(day), _likely(w, offset_s, shown, account_id, day))
            for w in ways
        ]
        if offset_s is not None
        else [],
        ways=camera_ways(shown, account_id, day, along),
        track_offset_s=offset_s if ways else None,
        track_offset_rough=rough_offset,
    )
    result.groups = await groups(db, account_id, day)
    result.together = _together(result, account_id)
    await _neighbor_days(db, account_id, with_partners, result, known, hidden)
    return result


def _offsets(assets: Iterable[Any]) -> dict[date, int]:
    """The offsets from UTC of the days (`camera_clock.offsets_by_date`), by the photos whose
    date is right (D-320), of every camera, hidden or not: the day lies the same either way."""
    return camera_clock.offsets_by_date(
        (a.local_taken_at, camera_clock.moment(a.clock_zone, a.taken_at))
        for a in assets
        if a.date_mark is None and a.local_taken_at is not None
    )


async def trip(
    db: AsyncSession, owner_id: uuid.UUID, camera: str, day: date
) -> tuple[datetime, datetime]:
    """The days of the journey of the camera around the day, by its clock: the days it took
    photos on one after another, with at most `IDLE_DAYS` without one between them. From the
    start of the first to the end of the last (the day itself when it took none on it)."""
    shown = [Asset.account_id == owner_id, clocks.camera_is(camera), Asset.is_trashed.is_(False)]
    taken = func.date(Asset.local_taken_at)
    days = set(
        await db.scalars(
            select(taken)
            .where(
                *shown,
                Asset.local_taken_at >= datetime.combine(day - timedelta(days=TRIP_MOST), time()),
                Asset.local_taken_at < datetime.combine(day + timedelta(days=TRIP_MOST), time()),
            )
            .distinct()
        )
    )
    first = last = day
    while any(first - timedelta(days=n) in days for n in range(1, IDLE_DAYS + 2)):
        first = max(d for d in days if first - timedelta(days=IDLE_DAYS + 1) <= d < first)
    while any(last + timedelta(days=n) in days for n in range(1, IDLE_DAYS + 2)):
        last = min(d for d in days if last < d <= last + timedelta(days=IDLE_DAYS + 1))
    return datetime.combine(first, time()), datetime.combine(last + timedelta(days=1), time())


async def latest_unlocated(db: AsyncSession, account_id: uuid.UUID) -> date | None:
    """The latest day with a photo of the account without a location, as the Day lays it."""
    highest = await db.scalar(
        select(func.max(Asset.local_taken_at)).where(*_shown(account_id, False), _has_day())
    )
    if highest is None:
        return None
    known = await clocks.load(db, account_id, False)
    margin = _most_shift(known, highest) + camera_clock.ZONE_SLACK + timedelta(days=1)
    lay = _Layer(db, account_id, False, known, None)
    return await lay.nearest(highest + margin, forward=False, unlocated=True)


async def _places(
    db: AsyncSession, located: list[Asset]
) -> dict[uuid.UUID, tuple[str, int | None]]:
    """Of the photos with a location, those whose location this app wrote: what put it there,
    and the shift of the clock it was set on the way of the Day with (D-337). One moved in Immich
    since is no longer ours."""
    last = await locations.last_applied(db, [a.id for a in located])
    return {
        a.id: (last[a.id].source, last[a.id].clock_shift_s)
        for a in located
        if a.id in last and locations.is_at(last[a.id], a.latitude, a.longitude)
    }


def merge_copies(photos: list[DayPhoto]) -> list[DayPhoto]:
    """Copies of one file of one camera, at the same time or whole hours apart, become one: the
    copy with a location (the earliest of them), else the earliest copy."""
    groups: dict[tuple[uuid.UUID, str, str, int | None], list[DayPhoto]] = defaultdict(list)
    for photo in photos:
        prefix, number = file_key(photo.file_name)
        groups[(photo.account_id, photo.camera, prefix, number)].append(photo)
    kept: list[DayPhoto] = []
    for members in groups.values():
        if len(members) == 1:
            kept.append(members[0])
            continue
        members.sort(key=lambda p: (not p.located, p.clock))
        first = members[0]
        for other in members[1:]:
            if _copy_of(first.clock, other.clock):
                first.copies.append(other.asset_id)
            else:
                kept.append(other)
        kept.append(first)
    return kept


def _copy_of(a: datetime, b: datetime) -> bool:
    apart = abs(a - b)
    if apart > COPY_MOST:
        return False
    hours = round(apart / timedelta(hours=1))
    return abs(apart - timedelta(hours=hours)) <= COPY_SLACK


OnTrack = Callable[[DayPhoto], Suggestion | None]


def _on_track(
    ways: list[tracks.Way], offset_s: int | None, account_id: uuid.UUID
) -> OnTrack | None:
    """Where the tracks put a photo of the account: by the tracks of the devices its camera went
    with that day only (D-330), the one nearest in time to a point."""
    if not ways or offset_s is None:
        return None
    lines = [(w, tracks.Line(w.points)) for w in ways]
    offset = timedelta(seconds=offset_s)

    def place(photo: DayPhoto) -> Suggestion | None:
        if photo.account_id != account_id:
            return None
        # A camera goes with a device on a day: the day the photo lies on.
        on = photo.time.date()
        joined = [(w, line) for w, line in lines if w.went_with(photo.camera, on)]
        at = (photo.time - offset).replace(tzinfo=UTC)
        spots = [(w, line.spot(at)) for w, line in joined]
        found = [(w, s) for w, s in spots if s is not None]
        if not found:
            return None
        way, best = min(found, key=lambda ws: ws[1].gap_s)
        return Suggestion(
            asset_id=photo.asset_id,
            latitude=best.latitude,
            longitude=best.longitude,
            radius_m=best.radius_m,
            before=None,
            after=None,
            gap_s=best.gap_s,
            track_id=way.device_id,
        )

    return place


# A camera seems to have gone with a track when its photos with a location lie this near it at
# their times (the median, of at least two).
LIKELY_M = 200.0


def _likely(
    way: tracks.Way, offset_s: int, photos: list[DayPhoto], account_id: uuid.UUID, day: date
) -> list[str]:
    """The cameras of the account not joined to the track that day whose photos with a location
    of their own (not set by a shift) lie on the track at their times: offered to be joined."""
    line = tracks.Line(way.points)
    offset = timedelta(seconds=offset_s)
    apart: dict[str, list[float]] = defaultdict(list)
    for p in photos:
        if (
            p.account_id != account_id
            or p.latitude is None
            or p.longitude is None
            or p.place_source in FROM_SHIFTS
            or p.time.date() != day
            or way.went_with(p.camera, day)
        ):
            continue
        spot = line.spot((p.time - offset).replace(tzinfo=UTC))
        if spot is not None:
            apart[p.camera].append(
                distance_m(p.latitude, p.longitude, spot.latitude, spot.longitude)
            )
    return sorted(
        camera
        for camera, found in apart.items()
        if len(found) >= 2 and statistics.median(found) <= LIKELY_M
    )


def camera_ways(
    photos: list[DayPhoto], account_id: uuid.UUID, day: date, along: Along
) -> list[DayWay]:
    """The ways of the day: of each camera with photos of the day with a location of their own
    (not set on a way or a track), with the account's cameras that went along it, and those of
    the others whose own photos with a location lie on it at their times (`LIKELY_M`)."""
    own = [p for p in photos if p.located and p.place_source not in FROM_SHIFTS]
    keys = sorted(
        {(p.account_id, p.camera) for p in own if not p.overlap},
        key=lambda k: (k[0] != account_id, k[1]),
    )
    found: list[DayWay] = []
    for key in keys:
        on_way = [p for p in own if (p.account_id, p.camera) == key]
        apart: dict[str, list[float]] = defaultdict(list)
        for p in own:
            if p.account_id != account_id or (p.account_id, p.camera) == key or p.overlap:
                continue
            point = _on_way(p, on_way)
            if point is not None and point.before is not None and point.after is not None:
                assert p.latitude is not None and p.longitude is not None
                apart[p.camera].append(
                    distance_m(p.latitude, p.longitude, point.latitude, point.longitude)
                )
        cameras = sorted(c for (owner, c), ways in along.items() if key in ways)
        found.append(
            DayWay(
                owner_id=key[0],
                camera=key[1],
                cameras=cameras,
                likely=sorted(
                    camera
                    for camera, distances in apart.items()
                    if camera not in cameras
                    and len(distances) >= 2
                    and statistics.median(distances) <= LIKELY_M
                ),
            )
        )
    return found


def _together(found: "Day", account_id: uuid.UUID) -> list[Together]:
    """The pairs that seem to have been together, not in one group yet."""
    grouped: dict[Member, int] = {m: i for i, g in enumerate(found.groups) for m in g}

    def apart(a: Member, b: Member) -> bool:
        return a not in grouped or grouped.get(a) != grouped.get(b)

    pairs: list[Together] = []
    seen: set[frozenset[Member]] = set()
    for way in found.ways:
        other = Member.of_camera(way.owner_id, way.camera)
        for camera in way.likely:
            mine = Member.of_camera(account_id, camera)
            key = frozenset((mine, other))
            if key not in seen and apart(mine, other):
                seen.add(key)
                pairs.append(Together(camera, other))
    for track in found.tracks:
        other = Member.of_track(track.way.device_id)
        for camera in track.likely:
            mine = Member.of_camera(account_id, camera)
            if apart(mine, other):
                pairs.append(Together(camera, other))
    return pairs


async def groups(db: AsyncSession, account_id: uuid.UUID, day: date) -> list[list[Member]]:
    """Those that were together on the day (D-337): the links of the cameras to the ways of
    others (D-336) and to the tracks (D-330), taken both ways, joined into groups."""
    edges: list[tuple[Member, Member]] = [
        (
            Member.of_camera(account_id, link.camera),
            Member.of_camera(link.way_owner_id, link.way_camera),
        )
        for link in await db.scalars(
            select(DayWayCamera).where(
                DayWayCamera.account_id == account_id, DayWayCamera.day == day
            )
        )
    ]
    edges += [
        (Member.of_camera(account_id, camera), Member.of_track(device_id))
        for device_id, camera in await db.execute(
            select(TrackDeviceCamera.device_id, TrackDeviceCamera.camera)
            .join(TrackDevice, TrackDevice.id == TrackDeviceCamera.device_id)
            .where(TrackDevice.account_id == account_id, TrackDeviceCamera.day == day)
        )
    ]
    parent: dict[Member, Member] = {}

    def root(m: Member) -> Member:
        while parent.setdefault(m, m) != m:
            m = parent[m]
        return m

    for a, b in edges:
        parent[root(a)] = root(b)
    found: dict[Member, list[Member]] = defaultdict(list)
    for m in list(parent):
        found[root(m)].append(m)

    def order(m: Member) -> tuple[int, str]:
        if m.device_id is not None:
            return (2, str(m.device_id))
        return (0 if m.owner_id == account_id else 1, m.camera or "")

    return sorted(
        (sorted(g, key=order) for g in found.values() if len(g) > 1),
        key=lambda g: order(g[0]),
    )


async def join(db: AsyncSession, account_id: uuid.UUID, day: date, members: list[Member]) -> None:
    """They were together on the day (D-337): one group of them and of the groups any of them is
    in; every camera of the account in it goes along the ways and the tracks of the others."""
    whole = set(members)
    for group in await groups(db, account_id, day):
        if whole & set(group):
            whole |= set(group)
    own = [m for m in whole if m.owner_id == account_id and m.camera is not None]
    if not own or len(whole) < 2:
        raise ApiError(422, "day_group_no_camera")
    for mine in own:
        assert mine.camera is not None
        for other in whole - {mine}:
            if other.device_id is not None:
                await db.execute(
                    pg_insert(TrackDeviceCamera)
                    .values(device_id=other.device_id, camera=mine.camera, day=day)
                    .on_conflict_do_nothing()
                )
            else:
                assert other.owner_id is not None and other.camera is not None
                await db.execute(
                    pg_insert(DayWayCamera)
                    .values(
                        account_id=account_id,
                        day=day,
                        way_owner_id=other.owner_id,
                        way_camera=other.camera,
                        camera=mine.camera,
                    )
                    .on_conflict_do_nothing()
                )
    await db.commit()


async def leave(db: AsyncSession, account_id: uuid.UUID, day: date, members: list[Member]) -> None:
    """They went on their own on the day: every link of each of them is gone (D-337)."""
    for m in members:
        if m.device_id is not None:
            await db.execute(
                delete(TrackDeviceCamera).where(
                    TrackDeviceCamera.device_id == m.device_id, TrackDeviceCamera.day == day
                )
            )
            continue
        mine = DayWayCamera.account_id == account_id, DayWayCamera.day == day
        await db.execute(
            delete(DayWayCamera).where(
                *mine, DayWayCamera.way_owner_id == m.owner_id, DayWayCamera.way_camera == m.camera
            )
        )
        if m.owner_id == account_id:
            await db.execute(delete(DayWayCamera).where(*mine, DayWayCamera.camera == m.camera))
            await db.execute(
                delete(TrackDeviceCamera).where(
                    TrackDeviceCamera.camera == m.camera,
                    TrackDeviceCamera.day == day,
                    TrackDeviceCamera.device_id.in_(
                        select(TrackDevice.id).where(TrackDevice.account_id == account_id)
                    ),
                )
            )
    await db.commit()


async def went_along(db: AsyncSession, account_id: uuid.UUID, day: date) -> Along:
    """The ways the cameras of the account went along on the day (D-336)."""
    found: Along = defaultdict(set)
    for link in await db.scalars(
        select(DayWayCamera).where(DayWayCamera.account_id == account_id, DayWayCamera.day == day)
    ):
        found[(account_id, link.camera)].add((link.way_owner_id, link.way_camera))
    return found


async def go_along(
    db: AsyncSession, account_id: uuid.UUID, day: date, way: clocks.Key, camera: str, on: bool
) -> None:
    """The camera of the account went along the way of another camera on the day, or not."""
    where = (
        DayWayCamera.account_id == account_id,
        DayWayCamera.day == day,
        DayWayCamera.way_owner_id == way[0],
        DayWayCamera.way_camera == way[1],
        DayWayCamera.camera == camera,
    )
    if on:
        exists = await db.scalar(select(DayWayCamera.camera).where(*where))
        if exists is None:
            db.add(
                DayWayCamera(
                    account_id=account_id,
                    day=day,
                    way_owner_id=way[0],
                    way_camera=way[1],
                    camera=camera,
                )
            )
    else:
        await db.execute(delete(DayWayCamera).where(*where))
    await db.commit()


def suggest(
    photos: list[DayPhoto], on_track: OnTrack | None = None, along: Along | None = None
) -> list[Suggestion]:
    """A point for each photo without a location: on a track at its time (`on_track`, D-329);
    else between the photos with one just before and after it in time, on the way of its own
    camera or of a camera it went along that day (`along`, D-336; lined up), as long as the way
    between them can be walked or driven; else at the nearer one. Nothing past `MOST_GAP`."""
    located = [p for p in photos if p.located]
    found: list[Suggestion] = []
    for photo in photos:
        if photo.located:
            continue
        tracked = on_track(photo) if on_track is not None else None
        if tracked is not None:
            found.append(tracked)
            continue
        own = (photo.account_id, photo.camera)
        ways = {own} | (along or {}).get(own, set())
        on_ways = [p for p in located if (p.account_id, p.camera) in ways]
        point = _on_way(photo, on_ways)
        if point is not None:
            found.append(point)
    return found


def _on_way(photo: DayPhoto, located: list[DayPhoto]) -> Suggestion | None:
    """The point for a photo between the photos with a location just before and after it."""
    before = max((p for p in located if p.time <= photo.time), key=lambda p: p.time, default=None)
    after = min((p for p in located if p.time > photo.time), key=lambda p: p.time, default=None)
    if before is not None and photo.time - before.time > MOST_GAP:
        before = None
    if after is not None and after.time - photo.time > MOST_GAP:
        after = None
    return _between(photo, before, after)


def left_behind(
    photos: list[DayPhoto],
    account_id: uuid.UUID,
    on_track: OnTrack | None = None,
    along: Along | None = None,
) -> list[Moved]:
    """The account's own photos of the day set on its way or on a track, whose point, found again
    with the shifts of the clocks as they are now (or tried), is more than `MOVED_M` from where
    they are. They are no reference for it themselves: a place they got from an older shift
    would only pull the way back to it."""
    on_way = {
        p.asset_id
        for p in photos
        if p.located
        and p.place_source in FROM_SHIFTS
        and p.account_id == account_id
        and not p.overlap
        # Only once the clock changed since (D-337): the ways joined may have changed too, and
        # those photos stay where the ways of then put them. Set before the shift was kept: as
        # before, by the way of now.
        and (p.set_shift_s is None or p.set_shift_s != p.shift_s)
    }
    if not on_way:
        return []
    by_id = {p.asset_id: p for p in photos}
    unplaced = [
        replace(p, latitude=None, longitude=None) if p.asset_id in on_way else p for p in photos
    ]
    found: list[Moved] = []
    for point in suggest(unplaced, on_track, along):
        photo = by_id[point.asset_id]
        if point.asset_id not in on_way or photo.latitude is None or photo.longitude is None:
            continue
        far = distance_m(photo.latitude, photo.longitude, point.latitude, point.longitude)
        if far > MOVED_M:
            found.append(
                Moved(
                    point.asset_id,
                    point.latitude,
                    point.longitude,
                    point.radius_m,
                    far,
                    point.track_id,
                )
            )
    return found


# Nearer than this, a photo is where the track has it already.
ON_TRACK_M = 1.0


def track_over(photos: list[DayPhoto], on_track: OnTrack | None) -> list[Moved]:
    """Where the tracks have the photos of the day that already have a location, the camera's
    too: to set them on the track instead, only when the user asks for it (D-356)."""
    if on_track is None:
        return []
    found: list[Moved] = []
    for photo in photos:
        if photo.latitude is None or photo.longitude is None or photo.overlap:
            continue
        spot = on_track(photo)
        if spot is None:
            continue
        far = distance_m(photo.latitude, photo.longitude, spot.latitude, spot.longitude)
        if far > ON_TRACK_M:
            found.append(
                Moved(
                    photo.asset_id,
                    spot.latitude,
                    spot.longitude,
                    spot.radius_m,
                    far,
                    spot.track_id,
                )
            )
    return found


def _between(photo: DayPhoto, before: DayPhoto | None, after: DayPhoto | None) -> Suggestion | None:
    if before is not None and after is not None:
        gap = (after.time - before.time).total_seconds()
        assert before.latitude is not None and before.longitude is not None
        assert after.latitude is not None and after.longitude is not None
        distance = distance_m(before.latitude, before.longitude, after.latitude, after.longitude)
        if gap > 0 and distance / gap <= MAX_SPEED_M_S:
            share = (photo.time - before.time).total_seconds() / gap
            nearest = min((photo.time - before.time), (after.time - photo.time)).total_seconds()
            return Suggestion(
                asset_id=photo.asset_id,
                latitude=before.latitude + (after.latitude - before.latitude) * share,
                longitude=before.longitude + (after.longitude - before.longitude) * share,
                radius_m=max(
                    min(BASE_RADIUS_M + distance / 4 + SPEED_M_S * nearest, MAX_RADIUS_M),
                    _rough(before, after),
                ),
                before=before.asset_id,
                after=after.asset_id,
                gap_s=nearest,
            )
    near = min(
        (p for p in (before, after) if p is not None),
        key=lambda p: abs(p.time - photo.time),
        default=None,
    )
    if near is None:
        return None
    assert near.latitude is not None and near.longitude is not None
    gap = abs(near.time - photo.time).total_seconds()
    return Suggestion(
        asset_id=photo.asset_id,
        latitude=near.latitude,
        longitude=near.longitude,
        radius_m=max(min(BASE_RADIUS_M + SPEED_M_S * gap, MAX_RADIUS_M), _rough(near)),
        before=near.asset_id if near.time <= photo.time else None,
        after=near.asset_id if near.time > photo.time else None,
        gap_s=gap,
    )


async def _cameras(db: AsyncSession, photos: list[DayPhoto], known: Clocks) -> list[DayCamera]:
    by_camera: dict[tuple[uuid.UUID, str], list[DayPhoto]] = defaultdict(list)
    for photo in photos:
        by_camera[(photo.account_id, photo.camera)].append(photo)
    found: list[DayCamera] = []
    for (owner_id, camera), of in by_camera.items():
        ids = {p.period_id for p in of if p.period_id is not None}
        every = known.periods(owner_id, camera) + known.owner_periods(owner_id, camera)
        periods = [p for p in every if p.id in ids]
        carry = None
        if not periods:
            carry = _carry(every, of)
            if carry is not None:
                carry.idle_days = await _idle_days(db, owner_id, camera, carry, of)
        found.append(
            DayCamera(
                owner_id=owner_id,
                camera=camera,
                label=camera_label(camera),
                photos=len(of),
                located=sum(p.located for p in of),
                periods=periods,
                carry=carry,
                differs=any(p.owner_shift_s is not None for p in of),
                timed=all(p.timed for p in of),
            )
        )
    # The cameras with locations (the way of the day) first, then by the number of photos.
    found.sort(key=lambda c: (c.located == 0, -c.photos, c.label))
    return found


def _carry(periods: list[Period], photos: list[DayPhoto]) -> Carry | None:
    """The period of the camera nearest the day by its clock, within `CARRY_DAYS` (the
    account's own before the owner's: those come first)."""
    first = min(p.clock for p in photos)
    last = max(p.clock for p in photos)
    best: Carry | None = None
    for period in periods:
        if period.valid_to is not None and period.valid_to <= first:
            days = (first.date() - period.valid_to.date()).days
        elif period.valid_from is not None and period.valid_from > last:
            days = (period.valid_from.date() - last.date()).days
        else:
            continue
        if days <= CARRY_DAYS and (best is None or days < best.days):
            best = Carry(period=period, days=max(days, 1))
    return best


async def _idle_days(
    db: AsyncSession, owner_id: uuid.UUID, camera: str, carry: Carry, photos: list[DayPhoto]
) -> int | None:
    """The whole days the camera took nothing on, between the day of the carried period and
    this one (by its clock)."""
    shown = [Asset.account_id == owner_id, clocks.camera_is(camera), Asset.is_trashed.is_(False)]
    first = datetime.combine(min(p.clock for p in photos).date(), time())
    last = datetime.combine(max(p.clock for p in photos).date(), time()) + timedelta(days=1)
    if carry.period.valid_to is not None and carry.period.valid_to <= first + timedelta(days=1):
        near = await db.scalar(
            select(func.max(Asset.local_taken_at)).where(*shown, Asset.local_taken_at < first)
        )
        idle = (first.date() - near.date()).days - 1 if near is not None else None
    else:
        near = await db.scalar(
            select(func.min(Asset.local_taken_at)).where(*shown, Asset.local_taken_at >= last)
        )
        idle = (near.date() - last.date()).days if near is not None else None
    return idle if idle is not None and idle > IDLE_DAYS else None


def cuts(photos: list[DayPhoto]) -> list[Cut]:
    """Where the file numbers of a camera go on while its clock goes back: once a day; the same
    step again and again is copies mixed in, not a clock set back."""
    found: list[Cut] = []
    by_camera: dict[tuple[uuid.UUID, str, str], list[tuple[int, DayPhoto]]] = defaultdict(list)
    for photo in photos:
        prefix, number = file_key(photo.file_name)
        # A camera that knows the moment goes back only when its zone does: laid right anyway.
        if number is not None and not photo.timed:
            by_camera[(photo.account_id, photo.camera, prefix)].append((number, photo))
    for (owner_id, camera, _), numbered in by_camera.items():
        numbered.sort(key=lambda np: (np[0], np[1].clock))
        steps: list[Cut] = []
        for (n1, p1), (n2, p2) in itertools.pairwise(numbered):
            back = p1.clock - p2.clock
            if 1 <= n2 - n1 <= 3 and STEP_BACK < back < timedelta(days=2):
                steps.append(Cut(owner_id, camera, p1.asset_id, p2.asset_id, -back.total_seconds()))
        if len(steps) == 1:
            found.extend(steps)
        elif steps:
            # Steps of their own size, each once: a clock set back now and then.
            for step in steps:
                alike = [
                    s for s in steps if abs(s.step_s - step.step_s) <= SAME_STEP.total_seconds()
                ]
                if len(alike) == 1:
                    found.append(step)
    return found


@dataclass
class CalendarDay:
    day: date
    photos: int
    # Without a location, with a day to place them on (`_has_day`).
    unlocated: int


async def _neighbor_days(
    db: AsyncSession,
    account_id: uuid.UUID,
    with_partners: bool,
    result: Day,
    known: Clocks,
    hidden: set[clocks.Key] | None,
) -> None:
    """The days next to it, and the first and the last, as the Day and its calendar lay the
    photos: by the shifts of the clocks and the moments, without scanners, the cameras left out
    and the photos whose date is right to no day (D-327)."""
    lay = _Layer(db, account_id, with_partners, known, hidden)
    day_start = datetime.combine(result.day, time())
    day_end = day_start + timedelta(days=1)
    result.previous = await lay.nearest(day_start, forward=False, unlocated=False)
    result.next = await lay.nearest(day_end, forward=True, unlocated=False)
    result.previous_unlocated = await lay.nearest(day_start, forward=False, unlocated=True)
    result.next_unlocated = await lay.nearest(day_end, forward=True, unlocated=True)
    shown = _shown(account_id, with_partners)
    lowest = await db.scalar(select(func.min(Asset.local_taken_at)).where(*shown, _has_day()))
    highest = await db.scalar(select(func.max(Asset.local_taken_at)).where(*shown, _has_day()))
    if lowest is not None and highest is not None:
        margin = _most_shift(known, lowest, highest) + camera_clock.ZONE_SLACK + timedelta(days=1)
        result.first = await lay.nearest(lowest - margin, forward=True, unlocated=False)
        result.last = await lay.nearest(highest + margin, forward=False, unlocated=False)


# Where a search for a day with photos ends; a reset clock is years off, not centuries.
FAR_START = datetime(1800, 1, 1)
FAR_END = datetime(2300, 1, 1)
# The first span looked through for a day next to one, growing this many times each step.
FIRST_SPAN = timedelta(days=8)
SPAN_GROWTH = 4


def _most_shift(known: Clocks, *clock: datetime) -> timedelta:
    """The most any period moves a photo at these times of its clock (and at its ends)."""
    most = 0
    for period in known.all():
        times = [*clock, *(t for t in (period.valid_from, period.valid_to) if t is not None)]
        most = max(most, *(abs(period.shift_at(t)) for t in times))
    return timedelta(seconds=most)


class _Layer:
    """The days with photos, laid as the Day lays them, over spans of time (`month`, and the
    days next to one)."""

    def __init__(
        self,
        db: AsyncSession,
        account_id: uuid.UUID,
        with_partners: bool,
        known: Clocks,
        hidden: set[clocks.Key] | None,
    ) -> None:
        self.db, self.account_id, self.with_partners = db, account_id, with_partners
        self.known, self.hidden = known, hidden or set()

    def _where(self, start: datetime, end: datetime) -> list[ColumnElement[bool]]:
        return [
            *_shown(self.account_id, self.with_partners),
            _has_day(),
            # A photo with its moment known lies by it: maybe hours from its clock.
            clocks.reaching(
                self.known, start - camera_clock.ZONE_SLACK, end + camera_clock.ZONE_SLACK
            ),
        ]

    async def days(
        self,
        start: datetime,
        end: datetime,
        by_camera: dict[date, dict[str, int]] | None = None,
    ) -> dict[date, list[int]]:
        """The days between `start` and `end` with photos laid on them: [photos, of them
        without a location and with a time of the day]; `by_camera` gets the photos of each
        camera of each day."""
        rows = await self.db.execute(
            select(
                Asset.account_id,
                Asset.camera_make,
                Asset.camera_model,
                Asset.local_taken_at,
                Asset.latitude,
                Asset.date_mark,
                Asset.clock_zone,
                Asset.taken_at,
            ).where(*self._where(start, end))
        )
        found_rows = [r for r in rows if not is_scanner(r.camera_make, r.camera_model)]
        offsets = _offsets(found_rows)
        counted: dict[date, list[int]] = defaultdict(lambda: [0, 0])
        for owner, make, model, taken, latitude, mark, zone, moment_at in found_rows:
            if taken is None:
                continue
            camera = camera_value(make, model)
            if (owner, camera) in self.hidden:
                continue
            shift_s = self.known.shift(owner, camera, taken, zone).shift_s
            laid = camera_clock.lay(taken, camera_clock.moment(zone, moment_at), shift_s, offsets)
            if not start <= laid < end:
                continue
            found = counted[laid.date()]
            found[0] += 1
            if by_camera is not None:
                of = by_camera.setdefault(laid.date(), {})
                of[camera] = of.get(camera, 0) + 1
            # Of them, those to place: with a time of the day and no location.
            if latitude is None and mark is None:
                found[1] += 1
        return counted

    async def nearest(self, bound: datetime, forward: bool, unlocated: bool) -> date | None:
        """The nearest day after `bound` (`forward`) or before it with photos laid on it, or
        with photos to place (`unlocated`): looked for over spans growing from the bound,
        until no photo can lie further."""
        span = FIRST_SPAN
        cursor = bound
        while FAR_START < cursor < FAR_END:
            if forward:
                low, high = cursor, min(cursor + span, FAR_END)
            else:
                low, high = max(cursor - span, FAR_START), cursor
            counted = await self.days(low, high)
            found = [
                d
                for d, (photos, to_place) in counted.items()
                if to_place or (not unlocated and photos)
            ]
            if found:
                return min(found) if forward else max(found)
            further = (high, FAR_END) if forward else (FAR_START, low)
            if not await self.db.scalar(select(Asset.id).where(*self._where(*further)).limit(1)):
                return None
            cursor = high if forward else low
            span *= SPAN_GROWTH
        return None


async def month(
    db: AsyncSession,
    account_id: uuid.UUID,
    first: date,
    with_partners: bool = True,
    hidden: set[clocks.Key] | None = None,
) -> list[CalendarDay]:
    """The days of the month (from its first day) with photos the Day shows on them, counted as
    it lays them: by the shifts of the clocks, without scanners, the cameras left out and the
    photos whose date is right to no day (D-320). The calendar of the Day."""
    start = datetime.combine(first.replace(day=1), time())
    end = datetime(start.year + start.month // 12, start.month % 12 + 1, 1)
    known = await clocks.load(db, account_id, with_partners)
    counted = await _Layer(db, account_id, with_partners, known, hidden).days(start, end)
    return [CalendarDay(day, *counted[day]) for day in sorted(counted)]


async def laid_days(
    db: AsyncSession,
    account_id: uuid.UUID,
    start: datetime,
    end: datetime,
    by_camera: dict[date, dict[str, int]] | None = None,
) -> dict[date, list[int]]:
    """The days between `start` and `end` (local times) with the account's own photos as the
    Day lays them: [photos, of them to place], and in `by_camera` those of each camera. The days
    of a GPS track (D-329)."""
    known = await clocks.load(db, account_id, False)
    return await _Layer(db, account_id, False, known, None).days(start, end, by_camera)


def _rough(*photos: DayPhoto) -> float:
    """The widest circle of the rough places among these photos (0 when all are exact)."""
    return max(place_marks.radius_of(p.place_mark) for p in photos)


@dataclass
class TrackFit:
    """The shift of the clock of a camera that lays its photos with a location of the day on a
    track (`tracks.fit`): offered, never set by itself (step 4 of D-329)."""

    device_id: uuid.UUID
    device_name: str
    fit: tracks.Fit


def fit_camera(
    found: Day, account_id: uuid.UUID, owner_id: uuid.UUID, camera: str
) -> TrackFit | None:
    """By the tracks of the devices the camera went with that day, else by every track of the
    day (the fit tells whether it went with one): the fit that puts the most of its photos on a
    track, the nearest of those. The photos are those with a location that did not follow from a
    shift (`FROM_SHIFTS`)."""
    if found.track_offset_s is None or not found.tracks:
        return None
    anchors = [
        tracks.Anchor(p.asset_id, p.time - timedelta(seconds=p.shift_s), p.latitude, p.longitude)
        for p in found.photos
        if p.account_id == owner_id
        and p.camera == camera
        and p.latitude is not None
        and p.longitude is not None
        and p.place_source not in FROM_SHIFTS
        # Its time is no clock of the camera (D-335).
        and not p.fixed
    ]
    ways = [t.way for t in found.tracks]
    joined = [w for w in ways if owner_id == account_id and w.went_with(camera, found.day)]
    others = [w for w in ways if w not in joined]
    for group in (joined, others):
        fits = [
            TrackFit(w.device_id, w.name, f)
            for w in group
            if (f := tracks.fit(anchors, w.points, found.track_offset_s)) is not None
        ]
        if fits:
            return min(fits, key=lambda t: (-t.fit.anchors, t.fit.median_m))
    return None
