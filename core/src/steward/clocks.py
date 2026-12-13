# SPDX-License-Identifier: AGPL-3.0-or-later
"""How far off the clocks of the cameras are (D-319), for the Day on the map.

Most cameras write the time their clock showed and no zone, and their clocks are off: set to the
zone at home on a journey, a few minutes fast, reset after a new battery. The account lines a
camera up with another one (or with the time of the place) by a shift, over a period by the
clock of the camera: `CameraClock`. The shift is only used inside the app; nothing is written to
Immich here.

One camera has many periods: a camera left on a shelf for months loses its time, a session, the
shelf again; a clock goes off by a minute a week, which a period follows by its drift a day.

A camera is of whose photos they are: the same model of a partner is another camera. A partner's
camera takes the periods its owner set, unless the account set its own for it; those then win,
and where they differ from the owner's the photo says so (back to the owner's: `reset`).

What was measured on a real library (`_dev/34-day-on-map.md`, 4b, 4c): pairs "one scene" of two
cameras taken within hours of each other give the shift on few days only, so the shift is set by
hand, carried from a day next to it, or read from a photo of a clock; a shift carried more than a
week is right in about two cases of three, so it is only offered.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import camera_clock, partners
from steward.gallery import CAMERA_SEPARATOR
from steward.models import Asset, CameraClock

SOURCES = ("manual", "carried", "pairs", "clock_photo")
# A shift past this is not a clock set to another zone or a few minutes off but a clock reset
# (2000-01-01 after a new battery): allowed, the photos of such a period are years off.
MAX_SHIFT_S = 50 * 365 * 24 * 3600
# Ten minutes a day is a broken clock already; a cheap one goes off by seconds.
MAX_DRIFT_S_PER_DAY = 600.0
DAY_S = 24 * 3600

Key = tuple[uuid.UUID, str]
# The id of a shift being tried (`Clocks.trying`), not set.
TRYING = uuid.UUID(int=0)


@dataclass(frozen=True)
class Period:
    id: uuid.UUID
    # Who set it, and whose camera it is.
    account_id: uuid.UUID
    owner_id: uuid.UUID
    camera: str
    valid_from: datetime | None
    valid_to: datetime | None
    shift_s: int
    drift_s_per_day: float
    relative_to: str | None
    source: str

    def covers(self, clock: datetime) -> bool:
        return (self.valid_from is None or clock >= self.valid_from) and (
            self.valid_to is None or clock < self.valid_to
        )

    def shift_at(self, clock: datetime) -> int:
        """The shift at the time `clock` of the camera: `shift_s` at the start, plus the drift."""
        if not self.drift_s_per_day or self.valid_from is None:
            return self.shift_s
        days = (clock - self.valid_from).total_seconds() / DAY_S
        return self.shift_s + round(self.drift_s_per_day * days)

    def clock_for(self, laid: datetime) -> datetime:
        """The time of the camera that is laid on `laid`: the other way round of `shift_at`."""
        if not self.drift_s_per_day or self.valid_from is None:
            return laid - timedelta(seconds=self.shift_s)
        rate = 1 + self.drift_s_per_day / DAY_S
        since = ((laid - self.valid_from).total_seconds() - self.shift_s) / rate
        return self.valid_from + timedelta(seconds=since)


def _period(row: CameraClock) -> Period:
    return Period(
        id=row.id,
        account_id=row.account_id,
        owner_id=row.owner_id,
        camera=row.camera,
        valid_from=row.valid_from,
        valid_to=row.valid_to,
        shift_s=row.shift_s,
        drift_s_per_day=row.drift_s_per_day or 0.0,
        relative_to=row.relative_to,
        source=row.source,
    )


@dataclass(frozen=True)
class Shift:
    """What a photo is laid on: the period it falls in (the account's own for the camera, else
    the owner's), its shift then, and the owner's shift where the account's differs from it."""

    period: Period | None
    shift_s: int
    owner_shift_s: int | None = None

    @property
    def of_owner(self) -> bool:
        """Taken from the owner of a partner's camera, not set by the account."""
        return self.period is not None and self.period.account_id != self.period.owner_id


NO_SHIFT = Shift(None, 0)


def _sorted(periods: list[Period]) -> list[Period]:
    return sorted(periods, key=lambda p: p.valid_from or datetime.min)


class Clocks:
    """The periods an account sees: those it set, and those its partners set for their cameras."""

    def __init__(self, account_id: uuid.UUID, periods: Iterable[Period]) -> None:
        self.account_id = account_id
        mine: dict[Key, list[Period]] = defaultdict(list)
        owners: dict[Key, list[Period]] = defaultdict(list)
        for period in periods:
            key = (period.owner_id, period.camera)
            if period.account_id == account_id:
                mine[key].append(period)
            elif period.account_id == period.owner_id:
                owners[key].append(period)
        self._mine = {key: _sorted(of) for key, of in mine.items()}
        self._owners = {key: _sorted(of) for key, of in owners.items()}
        self._trying: dict[Key, Period] = {}

    def trying(
        self,
        owner_id: uuid.UUID,
        camera: str,
        shift_s: int,
        valid_from: datetime | None,
        valid_to: datetime | None,
    ) -> None:
        """A shift being tried on the camera over these times of its clock, before it is set:
        it wins over every period there (the Day shows the photos as they would lie)."""
        self._trying[(owner_id, camera)] = Period(
            id=TRYING,
            account_id=self.account_id,
            owner_id=owner_id,
            camera=camera,
            valid_from=valid_from,
            valid_to=valid_to,
            shift_s=shift_s,
            drift_s_per_day=0.0,
            relative_to=None,
            source="manual",
        )

    def shift(
        self, owner_id: uuid.UUID, camera: str, clock: datetime, zone: str | None = None
    ) -> Shift:
        """The shift of the clock of a photo of the camera; none for a photo whose date the
        user set right (`zone` FIXED, D-335): its time is no clock."""
        if zone == camera_clock.FIXED:
            return NO_SHIFT
        key = (owner_id, camera)
        tried = self._trying.get(key)
        if tried is not None and tried.covers(clock):
            return Shift(tried, tried.shift_s)
        mine = next((p for p in self._mine.get(key, ()) if p.covers(clock)), None)
        theirs = next((p for p in self._owners.get(key, ()) if p.covers(clock)), None)
        if mine is None:
            return Shift(theirs, theirs.shift_at(clock)) if theirs else NO_SHIFT
        shift_s = mine.shift_at(clock)
        if owner_id == self.account_id:
            return Shift(mine, shift_s)
        owner_shift_s = theirs.shift_at(clock) if theirs else 0
        return Shift(mine, shift_s, owner_shift_s if owner_shift_s != shift_s else None)

    def time(
        self, owner_id: uuid.UUID, camera: str, clock: datetime, zone: str | None = None
    ) -> datetime:
        """The time of the day a photo is laid on: its clock plus the shift of its period."""
        return clock + timedelta(seconds=self.shift(owner_id, camera, clock, zone).shift_s)

    def periods(self, owner_id: uuid.UUID, camera: str) -> list[Period]:
        """The periods of the camera the account set."""
        return list(self._mine.get((owner_id, camera), ()))

    def owner_periods(self, owner_id: uuid.UUID, camera: str) -> list[Period]:
        """The periods the owner of a partner's camera set for it."""
        return list(self._owners.get((owner_id, camera), ()))

    def all(self) -> Iterator[Period]:
        for of in (*self._mine.values(), *self._owners.values()):
            yield from of
        yield from self._trying.values()

    def keys(self) -> set[Key]:
        return set(self._mine) | set(self._owners)


async def load(db: AsyncSession, account_id: uuid.UUID, with_partners: bool = True) -> Clocks:
    """The periods of the account, and those its partners set for their own cameras."""
    seen: ColumnElement[bool] = CameraClock.account_id == account_id
    if with_partners:
        seen = or_(
            seen,
            and_(
                CameraClock.account_id == CameraClock.owner_id,
                CameraClock.owner_id.in_(partners.sharing_with(account_id)),
            ),
        )
    rows = await db.scalars(select(CameraClock).where(seen))
    return Clocks(account_id, (_period(row) for row in rows))


def camera_is(value: str) -> ColumnElement[bool]:
    """The photos of the camera `value` (`camera_value`)."""
    make, _, model = value.partition(CAMERA_SEPARATOR)
    return and_(
        func.coalesce(Asset.camera_make, "") == make,
        func.coalesce(Asset.camera_model, "") == model,
    )


def reaching(known: Clocks, start: datetime, end: datetime) -> ColumnElement[bool]:
    """The photos that may be laid between `start` and `end`, for a query: those whose clock is
    there, and those of each period whose clock plus its shift is (a reset clock is years off).
    A few more than that (a period of the owner the account's own covers): the time decides."""
    reaches = [and_(Asset.local_taken_at >= start, Asset.local_taken_at < end)]
    for period in known.all():
        low, high = period.clock_for(start), period.clock_for(end)
        if period.valid_from is not None:
            low = max(low, period.valid_from)
        if period.valid_to is not None:
            high = min(high, period.valid_to)
        if low < high:
            reaches.append(
                and_(
                    Asset.account_id == period.owner_id,
                    camera_is(period.camera),
                    Asset.local_taken_at >= low,
                    Asset.local_taken_at < high,
                )
            )
    return or_(*reaches)


def _before(a: datetime | None, b: datetime | None) -> bool:
    """`a` (a start; None: no start) is before `b` (an end; None: no end)."""
    return a is None or b is None or a < b


def _narrow(row: CameraClock, valid_from: datetime | None, valid_to: datetime | None) -> None:
    """Narrows a period to a later start, the shift kept for the time left of it: a drifting
    clock is that much further off at the new start."""
    if valid_from is not None and row.valid_from is not None and row.drift_s_per_day:
        row.shift_s = _period(row).shift_at(valid_from)
    row.valid_from, row.valid_to = valid_from, valid_to


async def set_period(
    db: AsyncSession,
    account_id: uuid.UUID,
    camera: str,
    valid_from: datetime | None,
    valid_to: datetime | None,
    shift_s: int,
    source: str = "manual",
    relative_to: str | None = None,
    owner_id: uuid.UUID | None = None,
    drift_s_per_day: float = 0.0,
) -> CameraClock:
    """Sets the shift of the camera (of `owner_id`; the account's own by default) over the
    period: the periods of the account it overlaps are cut to what is left of them outside it
    (one around it becomes two), or dropped. Commits. The caller checks the account may see the
    photos of the owner."""
    owner = owner_id or account_id
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r}")
    if abs(shift_s) > MAX_SHIFT_S:
        raise ValueError("shift out of range")
    if abs(drift_s_per_day) > MAX_DRIFT_S_PER_DAY:
        raise ValueError("drift out of range")
    if drift_s_per_day and valid_from is None:
        raise ValueError("a drift needs a start")
    if valid_from is not None and valid_to is not None and valid_from >= valid_to:
        raise ValueError("empty period")
    rows = (
        await db.scalars(
            select(CameraClock).where(
                CameraClock.account_id == account_id,
                CameraClock.owner_id == owner,
                CameraClock.camera == camera,
            )
        )
    ).all()
    for row in rows:
        overlaps = _before(row.valid_from, valid_to) and _before(valid_from, row.valid_to)
        if not overlaps:
            continue
        left = valid_from is not None and (row.valid_from is None or row.valid_from < valid_from)
        right = valid_to is not None and (row.valid_to is None or row.valid_to > valid_to)
        if left and right:
            after = CameraClock(
                account_id=account_id,
                owner_id=owner,
                camera=camera,
                valid_from=row.valid_from,
                valid_to=row.valid_to,
                shift_s=row.shift_s,
                drift_s_per_day=row.drift_s_per_day,
                relative_to=row.relative_to,
                source=row.source,
            )
            _narrow(after, valid_to, row.valid_to)
            db.add(after)
            row.valid_to = valid_from
        elif left:
            row.valid_to = valid_from
        elif right:
            _narrow(row, valid_to, row.valid_to)
        else:
            await db.delete(row)
    added = CameraClock(
        account_id=account_id,
        owner_id=owner,
        camera=camera,
        valid_from=valid_from,
        valid_to=valid_to,
        shift_s=shift_s,
        drift_s_per_day=drift_s_per_day,
        relative_to=relative_to,
        source=source,
    )
    db.add(added)
    await db.commit()
    return added


async def remove(db: AsyncSession, account_id: uuid.UUID, period_id: uuid.UUID) -> bool:
    """Forgets a period the account set: its photos go back to the clock of the camera (or to
    the owner's periods). Commits."""
    result = await db.execute(
        delete(CameraClock).where(CameraClock.id == period_id, CameraClock.account_id == account_id)
    )
    await db.commit()
    return bool(getattr(result, "rowcount", 0))


async def reset(db: AsyncSession, account_id: uuid.UUID, owner_id: uuid.UUID, camera: str) -> int:
    """Forgets all the periods the account set for the camera: a partner's camera goes back to
    what its owner set, the account's own to its clock. Commits; answers how many."""
    result = await db.execute(
        delete(CameraClock).where(
            CameraClock.account_id == account_id,
            CameraClock.owner_id == owner_id,
            CameraClock.camera == camera,
        )
    )
    await db.commit()
    return int(getattr(result, "rowcount", 0) or 0)
