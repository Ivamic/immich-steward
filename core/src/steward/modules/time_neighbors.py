# SPDX-License-Identifier: AGPL-3.0-or-later
"""M1: located photos taken shortly before and after the asset.

Times are compared by the camera clock (`local_taken_at`, D-045): most old cameras store no time
zone, and one camera's clock is consistent with itself. Other cameras count with a lower weight,
since their clocks may be off or set to another zone. Where the account set how far off a clock
is (`steward.clocks`, D-319), the photos of that camera are taken at their clock plus the shift.
Two photos whose zones are in their files (`camera_clock.moment`, D-322) are compared by the
moments they were taken: a phone that changed its zone on the way stays in order.
"""

import math
from collections import Counter
from datetime import timedelta
from typing import Literal

from sqlalchemy import and_, func, or_, select

from steward import camera_clock, clocks, partners, place_marks
from steward.dates import is_timed, timed
from steward.gallery import CAMERA_SEPARATOR, SCANNER
from steward.models import Asset, LocationChange
from steward.modules.base import (
    CameraCount,
    Candidate,
    MarkerShape,
    ModuleContext,
    ModuleResult,
    TrackPoint,
)

# Score halves roughly every 40 minutes: 5 min ~ 0.92, 1 h ~ 0.37, 3 h ~ 0.05.
SCORE_TIME_S = 3600.0
OTHER_CAMERA_FACTOR = 0.6
# Error radius: a base plus walking speed times the time gap, capped.
BASE_RADIUS_M = 50.0
SPEED_M_S = 1.0
MAX_RADIUS_M = 20_000.0
# Faster than this between "before" and "after" means a wrong clock (or a plane): no interpolation.
MAX_SPEED_M_S = 70.0
# Candidates closer than this are merged.
MERGE_DISTANCE_M = 100.0
MAX_TRACK_POINTS = 200


class TimeNeighbors:
    id = "time_neighbors"
    version = "1"
    color = "#0969da"
    shape: MarkerShape = "circle"
    privacy: Literal["local", "external"] = "local"

    async def run(self, ctx: ModuleContext) -> ModuleResult:
        asset = ctx.asset
        if is_scanner(asset.camera_make, asset.camera_model):
            return ModuleResult(note="scanner")
        if not is_timed(asset.date_mark):
            # Its date is wrong or rough (D-320): no time to look around.
            return ModuleResult(note="date_marked")

        window = timedelta(hours=ctx.settings.time_neighbors_window_hours)
        known = await clocks.load(ctx.db, ctx.account.id, ctx.with_partners)
        own = camera_value(asset.camera_make, asset.camera_model)
        shift_s = known.shift(asset.account_id, own, asset.local_taken_at, asset.clock_zone).shift_s
        taken = asset.local_taken_at + timedelta(seconds=shift_s)
        own_moment = camera_clock.moment(asset.clock_zone, asset.taken_at)

        def laid(n: Asset) -> float:
            """Seconds from the asset to the photo, both on the time of the day: by their
            moments when both are known, else by their clocks; with the shifts of both."""
            camera = camera_value(n.camera_make, n.camera_model)
            moment = camera_clock.moment(n.clock_zone, n.taken_at)
            if own_moment is not None and moment is not None:
                other_s = known.shift(n.account_id, camera, n.local_taken_at, n.clock_zone).shift_s
                return (moment - own_moment).total_seconds() + other_s - shift_s
            return (
                known.time(n.account_id, camera, n.local_taken_at, n.clock_zone) - taken
            ).total_seconds()

        rows = (
            await ctx.db.scalars(
                select(Asset)
                .where(
                    # The account's photos and those its partners share with it (D-269).
                    partners.readable(ctx.account.id, ctx.with_partners),
                    Asset.is_trashed.is_(False),
                    or_(
                        and_(Asset.latitude.is_not(None), Asset.longitude.is_not(None)),
                        Asset.id.in_(list(ctx.pending)),
                    ),
                    Asset.id != asset.id,
                    # A photo with a wrong or rough date is no neighbor (D-320).
                    timed(),
                    # By its clock, a photo with a moment known may lie hours from it.
                    clocks.reaching(
                        known,
                        taken - window - camera_clock.ZONE_SLACK,
                        taken + window + camera_clock.ZONE_SLACK,
                    ),
                )
                # Nearest by the clock; by the time of the day below (shifts are few).
                .order_by(func.abs(func.extract("epoch", Asset.local_taken_at - taken)))
                .limit(2 * MAX_TRACK_POINTS)
            )
        ).all()
        apart = {n.id: laid(n) for n in rows}
        found = sorted(
            (
                n
                for n in rows
                if not is_scanner(n.camera_make, n.camera_model)
                and abs(apart[n.id]) <= window.total_seconds()
            ),
            key=lambda n: abs(apart[n.id]),
        )[:MAX_TRACK_POINTS]
        has_own = any((asset.camera_make, asset.camera_model))

        def excluded(value: str) -> bool:
            if ctx.same_camera_only and has_own:
                return value != own
            return value in ctx.exclude_cameras

        counts = Counter(camera_value(n.camera_make, n.camera_model) for n in found)
        cameras = [
            CameraCount(
                value=value,
                label=camera_label(value),
                count=count,
                same_camera=value == own and has_own,
                excluded=excluded(value),
            )
            # This camera first, then by number of photos.
            for value, count in sorted(counts.items(), key=lambda vc: (vc[0] != own, -vc[1]))
        ]
        neighbors = [n for n in found if not excluded(camera_value(n.camera_make, n.camera_model))]
        if not neighbors:
            return ModuleResult(note="no_neighbors", cameras=cameras, shift_s=shift_s)

        estimated = set(
            await ctx.db.scalars(
                select(LocationChange.asset_id).where(
                    LocationChange.asset_id.in_([n.id for n in neighbors]),
                    LocationChange.status == "applied",
                )
            )
        )
        # A location saved a moment ago wins over the one in the database.
        where = {n.id: ctx.pending.get(n.id, (n.latitude, n.longitude)) for n in neighbors}
        camera = (asset.camera_make, asset.camera_model)
        has_camera = any(camera)
        partner_names = await partners.names(
            ctx.db, {n.account_id for n in neighbors if n.account_id != ctx.account.id}
        )
        track = sorted(
            (
                TrackPoint(
                    asset_id=n.id,
                    latitude=where[n.id][0],  # type: ignore[arg-type]
                    longitude=where[n.id][1],  # type: ignore[arg-type]
                    # On the time of the day: the clock plus its shift.
                    local_taken_at=taken + timedelta(seconds=apart[n.id]),
                    delta_s=apart[n.id],
                    file_name=n.original_file_name,
                    camera=camera_label(camera_value(n.camera_make, n.camera_model)),
                    same_camera=has_camera and (n.camera_make, n.camera_model) == camera,
                    # Saved a moment ago: shown as it will be once sent, so that nothing
                    # changes on the screen when it is.
                    estimated=n.id in estimated or n.id in ctx.pending,
                    version=n.thumbhash,
                    partner=partner_names.get(n.account_id),
                    shift_s=known.shift(
                        n.account_id,
                        camera_value(n.camera_make, n.camera_model),
                        n.local_taken_at,
                        n.clock_zone,
                    ).shift_s,
                    # Saved a moment ago: as exact as the point the user set.
                    place_mark=None if n.id in ctx.pending else n.place_mark,
                )
                for n in neighbors
            ),
            key=lambda p: p.delta_s,
        )

        before = nearest([p for p in track if p.delta_s <= 0])
        after = nearest([p for p in track if p.delta_s > 0])
        track = [
            _with_role(p, "before" if p is before else "after" if p is after else None)
            for p in track
        ]
        candidates = [single(p) for p in (before, after) if p is not None]
        between = _between(before, after) if before and after else None
        if between:
            candidates.append(between)
        return ModuleResult(
            candidates=merge(candidates), track=track, cameras=cameras, shift_s=shift_s
        )


def camera_value(make: str | None, model: str | None) -> str:
    return f"{make or ''}{CAMERA_SEPARATOR}{model or ''}"


def camera_label(value: str) -> str:
    make, _, model = value.partition(CAMERA_SEPARATOR)
    # Models often repeat the make ("Canon" + "Canon EOS 600D").
    if make and model.lower().startswith(make.lower()):
        return model
    return " ".join(part for part in (make, model) if part)


def is_scanner(make: str | None, model: str | None) -> bool:
    return bool(SCANNER.search(f"{make or ''} {model or ''}"))


def nearest(points: list[TrackPoint]) -> TrackPoint | None:
    """The closest point in time, preferring the same camera."""
    same = [p for p in points if p.same_camera]
    pool = same or points
    return min(pool, key=lambda p: abs(p.delta_s), default=None)


def _with_role(point: TrackPoint, role: str | None) -> TrackPoint:
    if role is None:
        return point
    return TrackPoint(**{**point.__dict__, "role": role})


def _time_score(seconds: float) -> float:
    return math.exp(-abs(seconds) / SCORE_TIME_S)


def _camera_factor(*points: TrackPoint) -> float:
    return 1.0 if all(p.same_camera for p in points) else OTHER_CAMERA_FACTOR


def _radius(seconds: float) -> float:
    return min(BASE_RADIUS_M + SPEED_M_S * abs(seconds), MAX_RADIUS_M)


def _rough(*points: TrackPoint) -> float:
    """The circle of the roughest place among the points (D-321); 0 when all are exact."""
    return max(place_marks.radius_of(p.place_mark) for p in points)


def _evidence(*points: TrackPoint) -> dict[str, object]:
    return {
        "neighbors": [
            {
                "asset_id": str(p.asset_id),
                "file_name": p.file_name,
                "delta_s": p.delta_s,
                "same_camera": p.same_camera,
                "estimated": p.estimated,
                "version": p.version,
                "partner": p.partner,
                "shift_s": p.shift_s,
                "place_mark": p.place_mark,
            }
            for p in points
        ]
    }


def single(point: TrackPoint) -> Candidate:
    return Candidate(
        latitude=point.latitude,
        longitude=point.longitude,
        score=_time_score(point.delta_s) * _camera_factor(point),
        radius_m=max(_radius(point.delta_s), _rough(point)),
        kind="before" if point.delta_s <= 0 else "after",
        evidence=_evidence(point),
    )


def _between(before: TrackPoint, after: TrackPoint) -> Candidate | None:
    gap = after.delta_s - before.delta_s
    distance = distance_m(before.latitude, before.longitude, after.latitude, after.longitude)
    if gap <= 0 or distance / gap > MAX_SPEED_M_S:
        return None
    share = -before.delta_s / gap
    nearest_gap = min(-before.delta_s, after.delta_s)
    return Candidate(
        latitude=before.latitude + (after.latitude - before.latitude) * share,
        longitude=before.longitude + (after.longitude - before.longitude) * share,
        # Bounded on both sides: as good as the closer neighbor, a bit better.
        score=min(1.0, _time_score(nearest_gap) * _camera_factor(before, after) * 1.1),
        radius_m=max(
            min(BASE_RADIUS_M + distance / 4 + SPEED_M_S * nearest_gap, MAX_RADIUS_M),
            _rough(before, after),
        ),
        kind="between",
        evidence=_evidence(before, after) | {"share": share},
    )


def merge(candidates: list[Candidate]) -> list[Candidate]:
    """Best first; drops candidates within MERGE_DISTANCE_M of a better one."""
    kept: list[Candidate] = []
    for candidate in sorted(candidates, key=lambda c: c.score, reverse=True):
        if all(
            distance_m(c.latitude, c.longitude, candidate.latitude, candidate.longitude)
            >= MERGE_DISTANCE_M
            for c in kept
        ):
            kept.append(candidate)
    return kept


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(a))
