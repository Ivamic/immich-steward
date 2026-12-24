# SPDX-License-Identifier: AGPL-3.0-or-later
"""Places to check (D-360, D-361): where a camera seems to have jumped between two places.

One camera has one place at a time. Its photos in the order of time, with a location each: a move
from A to B and back near A is a case when one of the moves is faster than anything on a road, or
when the camera went between the same two places over and over (`check_repeats`, a setting of the
account). Measured on a real library of 56 thousand photos: 15 such cases, most of them places
set wrong by hand, a few a phone that lost its place for a moment.

Which of the two places is wrong is not guessed (D-218): both are shown, the user decides. Nothing
is saved but the answer "all is right", with the place it was about: a photo moved since is asked
about again. Nothing is written to Immich by itself.
"""

import asyncio
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from steward import camera_clock, clocks, locked
from steward.dates import timed
from steward.models import Asset, PlaceCheckOk
from steward.modules.time_neighbors import camera_value, distance_m, is_scanner

# The check an answer is about, for the others to come.
CAMERA_JUMP = "camera_jump"

# A move shorter than this is no jump: phones are off by this much inside buildings.
LEAST_M = 500.0
# Faster than this between two photos: not by road.
FAST_M_S = 150 / 3.6
# The camera is back within this long, or it is a journey.
BACK_WITHIN = timedelta(hours=24)
# One place: within this part of the way between the two, and at least this much.
SPOT_PART = 0.2
SPOT_LEAST_M = 100.0
# More photos of a camera than this at one very moment: the time was made up (scans, exports).
SAME_MOMENT_MOST = 5
# So many photos before and after a case are shown with it, when they are at its places.
AROUND = 10
# An answer holds while the photo is where it was.
SAME_PLACE_M = 1.0


@dataclass(frozen=True)
class Shot:
    id: uuid.UUID
    at: datetime
    latitude: float
    longitude: float


@dataclass
class Case:
    camera: str
    # In the order of time, and which of the two places each is at: 0 the first, 1 the other.
    shots: list[Shot]
    sides: list[int]
    # How many times the camera went from one place to the other.
    switches: int
    distance_m: float
    # One of the moves was too fast for a road.
    fast: bool
    # The first photo at the other place: names the case.
    id: uuid.UUID
    # The photos on both ends of the moves: the answer has to be about all of them.
    ends: set[uuid.UUID] = field(default_factory=set)
    ok: bool = False

    def point(self, side: int) -> tuple[float, float]:
        """Where most of the photos of the side are."""
        at = Counter(
            (s.latitude, s.longitude)
            for s, of in zip(self.shots, self.sides, strict=True)
            if of == side
        )
        return at.most_common(1)[0][0]


def _apart(a: Shot, b: Shot) -> float:
    return distance_m(a.latitude, a.longitude, b.latitude, b.longitude)


def find(camera: str, shots: list[Shot], repeats: int) -> list[Case]:
    """The cases of one camera (its photos in any order), the earliest first."""
    moments = Counter(s.at for s in shots)
    rows = sorted(
        (s for s in shots if moments[s.at] <= SAME_MOMENT_MOST), key=lambda s: (s.at, s.id)
    )
    # The moves: the index of the photo each ends at -> how far it was.
    moves = [
        (i, far)
        for i in range(1, len(rows))
        if (far := _apart(rows[i - 1], rows[i])) > LEAST_M
        and rows[i].at - rows[i - 1].at <= BACK_WITHIN
    ]
    cases: list[Case] = []
    n = 0
    while n < len(moves):
        case, used = _from_move(camera, rows, moves, n, repeats)
        if case is not None:
            cases.append(case)
            n += used
        else:
            n += 1
    return cases


def _from_move(
    camera: str, rows: list[Shot], moves: list[tuple[int, float]], n: int, repeats: int
) -> tuple[Case | None, int]:
    """The case that begins with the move `n`, and how many moves it takes."""
    first, far = moves[n]
    places = (rows[first - 1], rows[first])
    spot = max(SPOT_LEAST_M, SPOT_PART * far)

    def side_of(shot: Shot) -> int | None:
        away = [_apart(shot, place) for place in places]
        nearer = 0 if away[0] <= away[1] else 1
        return nearer if away[nearer] < spot else None

    ends = [first]
    side = 1
    for i, _ in moves[n + 1 :]:
        if rows[i].at - rows[ends[-1]].at > BACK_WITHIN:
            break
        # Every photo in between stayed there, and this one is back at the other place.
        if any(side_of(s) != side for s in rows[ends[-1] : i]) or side_of(rows[i]) != 1 - side:
            break
        ends.append(i)
        side = 1 - side
    if len(ends) < 2:
        return None, 0
    fast = any(
        _apart(rows[i - 1], rows[i])
        > FAST_M_S * max((rows[i].at - rows[i - 1].at).total_seconds(), 1)
        for i in ends
    )
    if not fast and len(ends) < repeats:
        return None, 0

    start, stop = first - 1, ends[-1] + 1
    while start > max(0, first - 1 - AROUND) and _near(rows, start - 1, start, side_of):
        start -= 1
    while stop < min(len(rows), ends[-1] + 1 + AROUND) and _near(rows, stop, stop - 1, side_of):
        stop += 1
    shown = rows[start:stop]
    case = Case(
        camera=camera,
        shots=shown,
        sides=[side_of(s) or 0 for s in shown],
        switches=len(ends),
        distance_m=far,
        fast=fast,
        id=rows[first].id,
        ends={rows[j].id for i in ends for j in (i - 1, i)},
    )
    return case, len(ends)


def _near(rows: list[Shot], i: int, beside: int, side_of: Callable[[Shot], int | None]) -> bool:
    """The photo `i` is at the same place as the one beside it, not long from it."""
    return (
        side_of(rows[i]) is not None
        and side_of(rows[i]) == side_of(rows[beside])
        and abs(rows[i].at - rows[beside].at) <= BACK_WITHIN
    )


async def load(db: AsyncSession, account_id: uuid.UUID, repeats: int) -> list[Case]:
    """The cases of the account, the answered ones too (`ok`); the photos of the locked folder
    only while it is open."""
    known = await clocks.load(db, account_id, with_partners=False)
    rows = await db.execute(
        select(
            Asset.id,
            Asset.camera_make,
            Asset.camera_model,
            Asset.local_taken_at,
            Asset.taken_at,
            Asset.clock_zone,
            Asset.latitude,
            Asset.longitude,
        ).where(
            Asset.account_id == account_id,
            Asset.is_trashed.is_(False),
            locked.shown(),
            timed(),
            Asset.latitude.is_not(None),
            Asset.longitude.is_not(None),
            # Known only to the city or so: far from the next photo by itself.
            Asset.place_mark.is_(None),
        )
    )
    # The photos whose moment is known apart from those with only the clock of the camera: the
    # two are not on one time, hours may lie between them.
    series: dict[tuple[str, bool], list[Shot]] = defaultdict(list)
    for r in rows:
        if not (r.camera_make or r.camera_model) or is_scanner(r.camera_make, r.camera_model):
            continue
        camera = camera_value(r.camera_make, r.camera_model)
        moment = camera_clock.moment(r.clock_zone, r.taken_at)
        at = moment or known.time(account_id, camera, r.local_taken_at, r.clock_zone)
        series[(camera, moment is not None)].append(Shot(r.id, at, r.latitude, r.longitude))
    # Tens of thousands of photos are gone through: not in the loop that serves the others.
    cases = await asyncio.to_thread(
        lambda: [c for (camera, _), shots in series.items() for c in find(camera, shots, repeats)]
    )
    answered = {
        row.asset_id: (row.latitude, row.longitude)
        for row in await db.scalars(
            select(PlaceCheckOk).where(
                PlaceCheckOk.account_id == account_id, PlaceCheckOk.kind == CAMERA_JUMP
            )
        )
    }
    for case in cases:
        case.ok = all(
            s.id in answered
            and distance_m(s.latitude, s.longitude, *answered[s.id]) <= SAME_PLACE_M
            for s in case.shots
            if s.id in case.ends
        )
    # What cannot be first, then what may be a walk; the most switches first, then the farthest.
    return sorted(cases, key=lambda c: (not c.fast, -c.switches, -c.distance_m, c.id))


async def set_ok(db: AsyncSession, assets: list[Asset], ok: bool) -> None:
    """The user's word that the photos are where they were taken, or taken back."""
    ids = [a.id for a in assets]
    await db.execute(
        delete(PlaceCheckOk).where(PlaceCheckOk.asset_id.in_(ids), PlaceCheckOk.kind == CAMERA_JUMP)
    )
    located = [a for a in assets if a.latitude is not None and a.longitude is not None]
    if ok and located:
        await db.execute(
            insert(PlaceCheckOk)
            .values(
                [
                    {
                        "asset_id": a.id,
                        "kind": CAMERA_JUMP,
                        "account_id": a.account_id,
                        "latitude": a.latitude,
                        "longitude": a.longitude,
                        "created_at": datetime.now(UTC),
                    }
                    for a in located
                ]
            )
            # Answered in another tab at the same moment.
            .on_conflict_do_nothing()
        )
    await db.commit()


def places_for(moved: list[Asset], others: list[Asset]) -> dict[uuid.UUID, tuple[float, float]]:
    """Where each of the photos goes when it was at the place of the others: to the point of the
    one of them nearest in time (by the clock of the one camera)."""
    points = [
        (o.local_taken_at, (o.latitude, o.longitude))
        for o in others
        if o.latitude is not None and o.longitude is not None
    ]
    return {
        a.id: min(points, key=lambda p: abs(p[0] - a.local_taken_at))[1] for a in moved if points
    }
