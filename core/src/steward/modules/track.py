# SPDX-License-Identifier: AGPL-3.0-or-later
"""The GPS tracks as a module of suggestions (D-329): where the tracks of the account were at
the time the photo was taken, by the shift of its camera's clock. Local: nothing leaves the core.

The time of the photo is its moment where its zone is in its file; otherwise the clock of its
camera with the shift, on the time of its day (the zone the photos of the day with one tell, else
the offset the tracks gave, else roughly their longitude), as the Day lays it. A device the
camera went with first, else the account's own way; each device gives at most one point.
"""

from datetime import UTC, datetime, time, timedelta
from typing import Literal

from sqlalchemy import select

from steward import camera_clock, clocks, tracks
from steward.dates import is_timed
from steward.models import Asset
from steward.modules.base import Candidate, MarkerShape, ModuleContext, ModuleResult
from steward.modules.time_neighbors import camera_value, is_scanner

# Around the clock, the tracks are looked up this far: its zone is not known before them.
SLACK = timedelta(hours=14)
# A point this near in time to one of the track is a sure one.
SURE_S = 60.0


class TrackModule:
    id = "track"
    version = "1"
    color = "#0f766e"
    shape: MarkerShape = "pentagon"
    privacy: Literal["local", "external"] = "local"

    async def run(self, ctx: ModuleContext) -> ModuleResult:
        asset = ctx.asset
        # The tracks are the account's: for its own photos, with a time of the day.
        if not await tracks.any_device(ctx.db, ctx.account.id):
            return ModuleResult(shown=False)
        if (
            asset.account_id != ctx.account.id
            or asset.local_taken_at is None
            or not is_timed(asset.date_mark)
            or is_scanner(asset.camera_make, asset.camera_model)
        ):
            return ModuleResult()
        camera = camera_value(asset.camera_make, asset.camera_model)
        known = await clocks.load(ctx.db, ctx.account.id, False)
        shift_s = known.shift(
            asset.account_id, camera, asset.local_taken_at, asset.clock_zone
        ).shift_s
        shift = timedelta(seconds=shift_s)
        moment = camera_clock.moment(asset.clock_zone, asset.taken_at)
        local = asset.local_taken_at
        start = (moment or local) - SLACK
        found = await tracks.ways(
            ctx.db,
            ctx.account.id,
            (start + shift).replace(tzinfo=UTC),
            (start + 2 * SLACK + shift).replace(tzinfo=UTC),
        )
        if not found:
            # No track then; none at all: nothing to show for it.
            if not await tracks.any_device(ctx.db, ctx.account.id):
                return ModuleResult(shown=False)
            return ModuleResult(note="no_track_then", shift_s=shift_s)
        if moment is not None:
            at = moment + shift
        else:
            offset_s = await _day_offset(ctx, local)
            if offset_s is None:
                offset_s, _ = tracks.offset_of(found)
            if offset_s is None:
                return ModuleResult(note="no_track_then", shift_s=shift_s)
            at = local + shift - timedelta(seconds=offset_s)
        at_utc = at.replace(tzinfo=UTC)
        # The day the photo lies on, as the Day has it: a camera goes with a device on a day.
        on = (local + shift).date()
        # Only the tracks the camera went with that day (D-330).
        joined = [w for w in found if w.went_with(camera, on)]
        candidates: list[Candidate] = []
        for way in joined:
            spot = tracks.spot(way.points, at_utc)
            if spot is None:
                continue
            candidates.append(
                Candidate(
                    latitude=spot.latitude,
                    longitude=spot.longitude,
                    score=1.0 / (1.0 + spot.gap_s / SURE_S),
                    radius_m=spot.radius_m,
                    kind="track",
                    evidence={
                        "device": way.name,
                        "device_id": str(way.device_id),
                        "gap_s": round(spot.gap_s),
                    },
                )
            )
        candidates.sort(key=lambda c: -c.score)
        if candidates:
            return ModuleResult(candidates=candidates, shift_s=shift_s)
        # A track there at that time, the camera not joined to it that day: said so, the Day
        # joins it.
        there = any(tracks.spot(w.points, at_utc) is not None for w in found if w not in joined)
        return ModuleResult(note="track_not_joined" if there else "no_track_then", shift_s=shift_s)


async def _day_offset(ctx: ModuleContext, local: datetime) -> int | None:
    """The offset of the day of the clock from UTC, as the photos of the account with a zone
    taken that day tell it (`camera_clock.offsets_by_date`), as the Day has it."""
    day = datetime.combine(local.date(), time())
    rows = await ctx.db.execute(
        select(Asset.local_taken_at, Asset.clock_zone, Asset.taken_at).where(
            Asset.account_id == ctx.account.id,
            Asset.local_taken_at >= day,
            Asset.local_taken_at < day + timedelta(days=1),
            Asset.clock_zone.in_(camera_clock.ZONED),
            Asset.date_mark.is_(None),
        )
    )
    found = camera_clock.offsets_by_date(
        (taken, camera_clock.moment(zone, moment)) for taken, zone, moment in rows
    )
    return found.get(local.date())
