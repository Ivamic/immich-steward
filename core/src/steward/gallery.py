# SPDX-License-Identifier: AGPL-3.0-or-later
"""Queries behind the gallery: filters, month buckets, assets of a month, filter options."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Float,
    Numeric,
    Select,
    and_,
    case,
    cast,
    exists,
    func,
    literal,
    or_,
    select,
    true,
    tuple_,
)
from sqlalchemy.dialects.postgresql import JSONPATH, aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from steward import locked, masks
from steward.camera_clock import ZONE_SLACK, ZONED
from steward.embeddings import located
from steward.marks import is_marked
from steward.models import (
    Account,
    Album,
    Asset,
    AssetAlbum,
    CameraClock,
    DetailMatch,
    ModuleRun,
    SimilarHint,
)
from steward.worker_queue import latest_run_failed, whole_photo

if TYPE_CHECKING:
    from steward.clocks import Period

DAY_S = 24 * 3600

# Disjoint groups the gallery can show in any combination. with: has a location (whatever its
# review status); todo: no location and not marked; skipped / not_applicable: no location and
# marked so by the user.
ShowCategory = Literal["todo", "with", "skipped", "not_applicable"]
Inclusion = Literal["off", "with", "only"]


def inclusion(value: str) -> Inclusion:
    """A filter value of the address: "true" (older links) and "with" add the category, "only"
    shows it alone, anything else leaves it out."""
    if value in ("true", "with"):
        return "with"
    return "only" if value == "only" else "off"


TypeFilter = Literal["all", "image", "video"]

# Separates make and model in the camera filter value.
CAMERA_SEPARATOR = "\x1f"
# Scanned photos carry the scan date, not the capture date (matched against "make model").
SCANNER = re.compile(r"scan|epson|perfection|coolscan|plustek|fujitsu fi-", re.IGNORECASE)
# Which located photo close in time makes a photo without a location "nearby": one by the
# same camera, or only by another one.
NearbyLevel = Literal["same_camera", "other_camera"]
# `failed_module` value: the latest run of any module failed.
ANY_MODULE = "any"


# A mark of the photos the filter can leave out ("without") or keep alone ("only"); not named in
# `GalleryFilter.marks`, it does not filter ("with" in the panel, D-289).
Presence = Literal["without", "only"]
MARKS = (
    "hinted",
    "geoclip_confident",
    "similar_confident",
    "details_confirmed",
    "nearby",
    "little_background",
    "people",
    "animals",
    "vehicles",
    "stacked",
    "spherical",
    "live",
    "date_marked",
    "place_marked",
    "failed",
)
# The confident hints of a photo without a location; "hinted" is any of them.
HINT_MARKS = ("geoclip_confident", "similar_confident", "details_confirmed", "nearby")
# The marks of what the module `objects` found in the photo (D-248) and their groups.
GROUP_MARKS = {"people": "person", "animals": "animal", "vehicles": "vehicle"}
# The projection Immich gives a 360 degree photo.
EQUIRECTANGULAR = "EQUIRECTANGULAR"
# `album_id` value: photos in no album of the account.
NO_ALBUM = "none"
Orientation = Literal["landscape", "portrait", "square"]
# A photo is square while its sides differ by at most this share (D-289).
SQUARE_WITHIN = 0.03


def orientation_sql(orientation: Orientation) -> ColumnElement[bool]:
    """SQL: the photo has the orientation, by its sides as Immich shows it (turned by its EXIF
    orientation and its edits). A photo whose sides are unknown has none."""
    ratio = cast(Asset.width, Float) / func.nullif(Asset.height, 0)
    if orientation == "landscape":
        return ratio > 1 + SQUARE_WITHIN
    if orientation == "portrait":
        return ratio < 1 - SQUARE_WITHIN
    return ratio.between(1 - SQUARE_WITHIN, 1 + SQUARE_WITHIN)


def presence(value: str | None) -> Presence | None:
    """A mark of the address: "true" (older links) and "only" keep the marked photos alone,
    "without" leaves them out, anything else does not filter."""
    if value in ("true", "only"):
        return "only"
    return "without" if value == "without" else None


@dataclass(frozen=True)
class GalleryFilter:
    # Empty means every group.
    show: frozenset[ShowCategory] = field(default_factory=frozenset)
    type: TypeFilter = "all"
    # Each make + CAMERA_SEPARATOR + model, as returned by camera_options(); "" means unknown
    # camera. Empty: any camera.
    cameras: frozenset[str] = frozenset()
    # An album of the account, or NO_ALBUM.
    album_id: UUID | Literal["none"] | None = None
    date_from: date | None = None
    date_to: date | None = None
    # Any of these orientations; empty: any.
    orientations: frozenset[Orientation] = frozenset()
    # The archive and the locked folder (while it is open, D-216): left out ("off"), shown with
    # the timeline ("with"), or shown without the timeline ("only"). "only" on either hides the
    # timeline; each that is not off adds its photos.
    archive: Inclusion = "off"
    locked_folder: Inclusion = "off"
    # The marks (MARKS) filtered by, see `mark`.
    marks: dict[str, Presence] = field(default_factory=dict)
    # What the marks are measured by: the confidence from which GeoCLIP places a photo and a
    # located photo is similar enough; the personal settings that say from how many shared
    # details a place is confirmed (`masks.enough`) and which groups leave next to no
    # background; how close in time a located photo makes another one "nearby".
    geoclip_from: float = 1.0
    similar_from: float = 1.0
    personal: dict[str, Any] = field(default_factory=dict)
    nearby_minutes: float = 0.0
    # The periods the owner set for the clocks of their cameras (`own_periods`, D-319): the
    # "nearby" is by the time of the day.
    clock_periods: tuple["Period", ...] = ()
    # "failed": the latest run of this module (`ANY_MODULE`: of any module) failed (with this
    # failure code, if set).
    failed_module: str = "any"
    failure: str | None = None
    # The order of the gallery: oldest first instead of newest first (D-233). Not a condition:
    # only how the photos are listed and paged through.
    oldest_first: bool = False
    # An Immich stack as one photo, as Immich shows it (D-312): the photo it shows for the stack
    # when that one is in the filter, otherwise the first one in the gallery order that is.
    stacks_one: bool = False

    def mark(self, name: str) -> ColumnElement[bool]:
        """SQL: the photo has the mark. The hints are of photos without a location only."""
        if name == "hinted":
            # Any confident hint: what the set "a place can be set" is about.
            return or_(*(self.mark(hint) for hint in HINT_MARKS))
        if name == "geoclip_confident":
            return and_(Asset.latitude.is_(None), geoclip_confident(self.geoclip_from))
        if name == "similar_confident":
            return and_(~located(), similar_confident(self.similar_from))
        if name == "details_confirmed":
            return and_(~located(), details_confirmed(self.personal))
        if name == "nearby":
            return located_nearby(self.nearby_minutes, self.clock_periods)
        if name == "little_background":
            return masks.little_background_sql(masks.shown_groups(self.personal))
        if name in GROUP_MARKS:
            return masks.has_group_sql(GROUP_MARKS[name])
        if name == "stacked":
            # In an Immich stack, as the last sync read them (`sync.sync_stacks`).
            return Asset.stack_id.is_not(None)
        if name == "spherical":
            # A 360 degree photo, as its mark on the tile says (`api.assets.is_spherical`); never
            # NULL, so that "without" keeps the photos without a projection.
            return func.upper(func.coalesce(Asset.projection, "")) == EQUIRECTANGULAR
        if name == "live":
            # A Live Photo: Immich keeps its moving part as a hidden video.
            return Asset.live_video_id.is_not(None)
        if name == "date_marked":
            # Its date marked wrong or rough by the user (D-320).
            return Asset.date_mark.is_not(None)
        if name == "place_marked":
            # Its location marked rough by the user (D-321).
            return and_(Asset.place_mark.is_not(None), Asset.latitude.is_not(None))
        if name == "failed":
            module = None if self.failed_module == ANY_MODULE else self.failed_module
            return latest_run_failed(module, self.failure)
        raise ValueError(name)

    def conditions(self, account: Account, *, collapsed: bool = True) -> list[ColumnElement[bool]]:
        """SQL: the photos of the filter; with `stacks_one` (unless not `collapsed`) one photo of
        each stack."""
        result = self._conditions(account)
        if self.stacks_one and collapsed:
            result.append(_stack_representative(result, self.oldest_first))
        return result

    def _conditions(self, account: Account) -> list[ColumnElement[bool]]:
        result: list[ColumnElement[bool]] = [
            Asset.account_id == account.id,
            Asset.is_trashed.is_(False),
        ]
        only = "only" in (self.archive, self.locked_folder)
        visible = [] if only else ["timeline"]
        if self.archive != "off":
            visible.append("archive")
        if self.locked_folder != "off":
            result.append(
                or_(
                    Asset.visibility.in_(visible),
                    and_(Asset.visibility == "locked", locked.folder_open()),
                )
            )
        else:
            result.append(Asset.visibility.in_(visible))
        if self.show:
            result.append(or_(*(_show_condition(category) for category in sorted(self.show))))
        if self.type != "all":
            result.append(Asset.type == self.type.upper())
        if self.cameras:
            make = func.coalesce(Asset.camera_make, "")
            model = func.coalesce(Asset.camera_model, "")
            result.append(
                tuple_(make, model).in_(
                    [tuple(c.partition(CAMERA_SEPARATOR)[::2]) for c in sorted(self.cameras)]
                )
            )
        if self.album_id == NO_ALBUM:
            result.append(~exists().where(AssetAlbum.asset_id == Asset.id))
        elif self.album_id is not None:
            result.append(
                Asset.id.in_(
                    select(AssetAlbum.asset_id).where(AssetAlbum.album_id == self.album_id)
                )
            )
        if self.date_from is not None:
            result.append(
                Asset.local_taken_at >= datetime.combine(self.date_from, datetime.min.time())
            )
        if self.date_to is not None:
            end = datetime.combine(self.date_to + timedelta(days=1), datetime.min.time())
            result.append(Asset.local_taken_at < end)
        if self.orientations:
            result.append(or_(*(orientation_sql(o) for o in sorted(self.orientations))))
        for name in MARKS:
            if name in self.marks:
                marked = self.mark(name)
                result.append(marked if self.marks[name] == "only" else ~marked)
        return result


def _stack_representative(
    conditions: list[ColumnElement[bool]], oldest_first: bool
) -> ColumnElement[bool]:
    """SQL: not in a stack, or the one photo standing for its stack among those of the filter:
    the photo Immich shows for it, else the first in the gallery order. Ranked among the photos
    of stacks alone, so that a library with few stacks pays little for it."""
    ranked = (
        select(
            Asset.id.label("id"),
            func.row_number()
            .over(
                partition_by=Asset.stack_id,
                order_by=(Asset.stack_primary.desc(), *gallery_order(oldest_first)),
            )
            .label("rank"),
        )
        .where(*conditions, Asset.stack_id.is_not(None))
        .subquery("stack_ranked")
    )
    return or_(
        Asset.stack_id.is_(None),
        Asset.id.in_(select(ranked.c.id).where(ranked.c.rank == 1)),
    )


async def stack_counts(
    db: AsyncSession, account: Account, gallery_filter: GalleryFilter, stack_ids: set[UUID]
) -> dict[UUID, int]:
    """How many photos of the filter each stack has: the number on the tile standing for it."""
    if not stack_ids:
        return {}
    rows = await db.execute(
        select(Asset.stack_id, func.count())
        .where(
            *gallery_filter.conditions(account, collapsed=False),
            Asset.stack_id.in_(stack_ids),
        )
        .group_by(Asset.stack_id)
    )
    return {stack_id: count for stack_id, count in rows if stack_id is not None}


def _show_condition(category: ShowCategory) -> ColumnElement[bool]:
    if category == "with":
        return Asset.latitude.is_not(None)
    status = "new" if category == "todo" else category
    return and_(Asset.latitude.is_(None), Asset.review_status == status)


def geoclip_confident(min_score: float) -> ColumnElement[bool]:
    """The asset has a GeoCLIP result with a candidate at least this confident."""
    return exists().where(
        ModuleRun.asset_id == Asset.id,
        ModuleRun.module_id == "geoclip",
        ModuleRun.status == "done",
        whole_photo(),
        func.jsonb_path_exists(
            ModuleRun.candidates,
            literal("$[*] ? (@.score >= $min)", JSONPATH),
            func.jsonb_build_object("min", min_score),
        ),
    )


def similar_confident(min_score: float) -> ColumnElement[bool]:
    """A photo with a location is at least this confidently similar (`steward.similar_hints`),
    and the photo is not marked as showing nothing of the place: its view tells no place. Here,
    not in the hints, which are computed once a day; a mark is set any time."""
    return and_(
        exists().where(SimilarHint.asset_id == Asset.id, SimilarHint.score >= min_score),
        ~is_marked(),
    )


def details_confirmed(personal: dict[str, Any]) -> ColumnElement[bool]:
    """A photo with a location shares enough details with the photo (the `details` module of
    workers, D-225; from fewer when people and animals were left out first, `masks.enough`): the
    suggestion of similar photos the card shows as confirmed. The
    comparison counts whichever of the two it was asked about; a photo marked as showing nothing
    of the place is left out, as for `similar_confident`."""
    other = aliased(Asset)
    has_place = and_(
        other.latitude.is_not(None), other.longitude.is_not(None), other.is_trashed.is_(False)
    )
    asked = exists().where(
        DetailMatch.asset_id == Asset.id,
        masks.enough(personal),
        other.id == DetailMatch.other_id,
        has_place,
    )
    named = exists().where(
        DetailMatch.other_id == Asset.id,
        masks.enough(personal),
        other.id == DetailMatch.asset_id,
        has_place,
    )
    return and_(or_(asked, named), ~is_marked())


def is_scan(asset: Any = Asset) -> ColumnElement[bool]:
    """SQL twin of `time_neighbors.is_scanner`."""
    camera = func.concat_ws(
        " ", func.coalesce(asset.camera_make, ""), func.coalesce(asset.camera_model, "")
    )
    result: ColumnElement[bool] = camera.op("~*")(SCANNER.pattern)
    return result


def _seconds(value: Any) -> ColumnElement[timedelta]:
    interval: ColumnElement[timedelta] = func.make_interval(0, 0, 0, 0, 0, 0, value)
    return interval


def _is_camera(asset: Any, camera: str) -> ColumnElement[bool]:
    make, _, model = camera.partition(CAMERA_SEPARATOR)
    return and_(
        func.coalesce(asset.camera_make, "") == make,
        func.coalesce(asset.camera_model, "") == model,
    )


def _covers(period: "Period", clock: ColumnElement[datetime]) -> ColumnElement[bool]:
    conditions = []
    if period.valid_from is not None:
        conditions.append(clock >= period.valid_from)
    if period.valid_to is not None:
        conditions.append(clock < period.valid_to)
    return and_(true(), *conditions)


def _own_period(period: "Period", asset: Any) -> ColumnElement[bool]:
    """The period is the one its owner set for the camera of `asset`, and covers it."""
    return and_(
        asset.account_id == period.owner_id,
        _is_camera(asset, period.camera),
        _covers(period, asset.local_taken_at),
    )


def _shift_of(period: "Period", clock: ColumnElement[datetime]) -> ColumnElement[Any]:
    """SQL twin of `clocks.Period.shift_at`."""
    if not period.drift_s_per_day or period.valid_from is None:
        return literal(period.shift_s)
    days = func.extract("epoch", clock - period.valid_from) / DAY_S
    return func.round(period.shift_s + period.drift_s_per_day * days)


def own_time(periods: Sequence["Period"], asset: Any = Asset) -> ColumnElement[datetime]:
    """SQL twin of `clocks.Clocks.time` for the owners' own periods (`own_periods`): the clock of
    the photo plus the shift of the period its owner set for the camera (D-319), the drift
    included. The periods are few and are written into the query: no subquery per photo."""
    clock = asset.local_taken_at
    if not periods:
        result: ColumnElement[datetime] = clock
        return result
    shifted: ColumnElement[datetime] = case(
        *((_own_period(p, asset), clock + _seconds(_shift_of(p, clock))) for p in periods),
        else_=clock,
    )
    return shifted


def _clock_for(period: "Period", laid: ColumnElement[datetime]) -> ColumnElement[datetime]:
    """SQL twin of `clocks.Period.clock_for`."""
    if not period.drift_s_per_day or period.valid_from is None:
        result: ColumnElement[datetime] = laid - timedelta(seconds=period.shift_s)
        return result
    rate = 1 + period.drift_s_per_day / DAY_S
    since = (func.extract("epoch", laid - period.valid_from) - period.shift_s) / rate
    clock: ColumnElement[datetime] = literal(period.valid_from) + _seconds(since)
    return clock


def _laid_range(period: "Period", window: timedelta) -> tuple[datetime | None, datetime | None]:
    """The times of the day the period lays its photos on, widened by `window`."""
    low = high = None
    if period.valid_from is not None:
        low = period.valid_from + timedelta(seconds=period.shift_at(period.valid_from)) - window
    if period.valid_to is not None:
        high = period.valid_to + timedelta(seconds=period.shift_at(period.valid_to)) + window
    return low, high


def _meets(period: "Period", start: datetime | None, end: datetime | None) -> bool:
    """The period covers some of the clock times from `start` to `end` (None: open)."""
    return (period.valid_to is None or start is None or period.valid_to > start) and (
        period.valid_from is None or end is None or period.valid_from <= end
    )


def _most_shift(period: "Period") -> int:
    """The largest shift the period gives (by its ends; with no ends, the drift cannot grow)."""
    ends = [t for t in (period.valid_from, period.valid_to) if t is not None]
    return max((abs(period.shift_at(t)) for t in ends), default=abs(period.shift_s))


async def own_periods(db: AsyncSession, owner_ids: Any) -> tuple["Period", ...]:
    """The periods the owners (ids, or a subquery of them) set for their own cameras (D-319):
    what the gallery lays their photos by. Not the partners' own ones: the gallery is of one's
    own photos, as the owner set their clocks."""
    from steward.clocks import _period

    rows = await db.scalars(
        select(CameraClock).where(
            CameraClock.owner_id == CameraClock.account_id, CameraClock.owner_id.in_(owner_ids)
        )
    )
    return tuple(_period(row) for row in rows)


def located_nearby(
    minutes: float, periods: Sequence["Period"] = (), same_camera: bool = False
) -> ColumnElement[bool]:
    """The asset has no location, and another photo of the account taken at most this many
    minutes before or after has one; with `same_camera`, by the same camera. On the time of the
    day: the clocks plus the shifts the owners set for them (`periods`, from `own_periods`,
    D-319); two photos whose zones are in their files, by the moments they were taken, as time
    neighbors compare them (D-322в: a phone that changed its zone on the way stays in order).
    As for time neighbors: archived photos count, trashed ones and scans do not."""
    window = timedelta(minutes=minutes)
    shifting = [p for p in periods if p.shift_s or p.drift_s_per_day]
    taken = own_time(shifting, Asset)
    low, high = taken - window, taken + window

    def timed(asset: Any) -> ColumnElement[bool]:
        # NULL-safe: a photo with no zone known is not timed, and its pairs are by the clock.
        return and_(func.coalesce(asset.clock_zone, "").in_(ZONED), asset.taken_at.is_not(None))

    def near(neighbor: Any, by_moment: bool = False) -> list[ColumnElement[bool]]:
        both = and_(timed(Asset), timed(neighbor))
        conditions = [
            both if by_moment else ~both,
            neighbor.account_id == Asset.account_id,
            neighbor.is_trashed.is_(False),
            neighbor.latitude.is_not(None),
            neighbor.id != Asset.id,
            ~is_scan(neighbor),
            neighbor.date_mark.is_(None),
        ]
        if same_camera:
            conditions += [
                neighbor.camera_make.is_not_distinct_from(Asset.camera_make),
                neighbor.camera_model.is_not_distinct_from(Asset.camera_model),
                or_(Asset.camera_make.is_not(None), Asset.camera_model.is_not(None)),
            ]
        return conditions

    # By the clock (most photos have no shift), and by each period whose photos are laid there:
    # each by the index of the times; a period only where the photo is near the times it lays.
    plain = aliased(Asset)
    found: list[ColumnElement[bool]] = [
        exists().where(
            *near(plain),
            plain.local_taken_at.between(low, high),
            own_time(shifting, plain).between(low, high),
        )
    ]
    # Both with their moments known: by them, through the index of the moments
    # (`ix_asset_account_taken_at`); the clocks, no further apart than the zones of the Earth
    # (`ZONE_SLACK`, as the Day takes them), bound it too: measured faster with both (D-327).
    by_moment = aliased(Asset)
    found.append(
        exists().where(
            *near(by_moment, by_moment=True),
            by_moment.local_taken_at.between(
                Asset.local_taken_at - window - ZONE_SLACK,
                Asset.local_taken_at + window + ZONE_SLACK,
            ),
            by_moment.taken_at.between(Asset.taken_at - window, Asset.taken_at + window),
        )
    )
    # The photo itself may be shifted by at most this much: what its own clock is compared by.
    most = timedelta(seconds=max((_most_shift(p) for p in shifting), default=0))
    for period in shifting:
        shifted = aliased(Asset)
        start, end = _laid_range(period, window)
        start, end = start and start - most, end and end + most
        # The photo there is shifted by one of the periods that reach that time, if any: the
        # others are left out of the query, so that it stays small however many there are.
        here = own_time([p for p in shifting if _meets(p, start, end)], Asset)
        found.append(
            and_(
                Asset.account_id == period.owner_id,
                *([Asset.local_taken_at >= start] if start is not None else []),
                *([Asset.local_taken_at <= end] if end is not None else []),
                exists().where(
                    *near(shifted),
                    shifted.local_taken_at.between(
                        _clock_for(period, here - window), _clock_for(period, here + window)
                    ),
                    _own_period(period, shifted),
                ),
            )
        )
    return and_(Asset.latitude.is_(None), ~is_scan(), Asset.date_mark.is_(None), or_(*found))


async def nearby_levels(
    db: AsyncSession, asset_ids: list[UUID], minutes: float
) -> dict[UUID, NearbyLevel]:
    """Of the given assets, those with a located photo nearby in time, and by which camera."""
    if not asset_ids:
        return {}
    owners = select(Asset.account_id).where(Asset.id.in_(asset_ids)).distinct()
    periods = await own_periods(db, owners)
    same = located_nearby(minutes, periods, same_camera=True).label("same")
    rows = await db.execute(
        select(Asset.id, same).where(Asset.id.in_(asset_ids), located_nearby(minutes, periods))
    )
    return {row.id: "same_camera" if row.same else "other_camera" for row in rows}


# Heat map cells by level: coordinates rounded to this many decimals. The coarse cells of about
# 100 m are for an overview; close up their grid shows, so there the map takes the fine ones of
# about 11 m.
HEATMAP_DECIMALS = {"coarse": 3, "fine": 4}
# A cell is drawn where its photos are on average, rounded to about 1 m.
HEATMAP_POINT_DECIMALS = 5


def _located(account: Account) -> list[ColumnElement[bool]]:
    return [
        Asset.account_id == account.id,
        Asset.is_trashed.is_(False),
        locked.shown(),
        Asset.latitude.is_not(None),
        Asset.longitude.is_not(None),
    ]


async def heatmap_version(db: AsyncSession, account: Account) -> str:
    """Changes whenever a photo gets, loses or changes its location: for the ETag."""
    row = (
        await db.execute(
            select(func.count(), func.sum(Asset.latitude), func.sum(Asset.longitude)).where(
                *_located(account)
            )
        )
    ).one()
    return f"{row[0]}-{row[1] or 0:.6f}-{row[2] or 0:.6f}"


async def heatmap_cells(db: AsyncSession, account: Account, level: str = "coarse") -> list[float]:
    """Where the located photos of the account are, as cells of the level: a flat list of
    latitude, longitude and number of photos, cell after cell. The point of a cell is the average
    of its photos, not a corner of the grid: the grid would show as rows of spots close up.
    Archived photos count, trashed ones do not; the gallery filter does not apply."""
    decimals = HEATMAP_DECIMALS[level]
    lat = func.round(func.cast(Asset.latitude, Numeric), decimals)
    lon = func.round(func.cast(Asset.longitude, Numeric), decimals)
    rows = await db.execute(
        select(func.avg(Asset.latitude), func.avg(Asset.longitude), func.count())
        .where(*_located(account))
        .group_by(lat, lon)
    )
    cells: list[float] = []
    for cell_lat, cell_lon, count in rows:
        cells += [
            round(float(cell_lat), HEATMAP_POINT_DECIMALS),
            round(float(cell_lon), HEATMAP_POINT_DECIMALS),
            count,
        ]
    return cells


async def geoclip_confident_ids(
    db: AsyncSession, asset_ids: list[UUID], min_score: float
) -> set[UUID]:
    """Of the given assets, those without a location that GeoCLIP places confidently."""
    if not asset_ids:
        return set()
    rows = await db.scalars(
        select(Asset.id).where(
            Asset.id.in_(asset_ids), Asset.latitude.is_(None), geoclip_confident(min_score)
        )
    )
    return set(rows)


async def details_confirmed_ids(
    db: AsyncSession, asset_ids: list[UUID], personal: dict[str, Any]
) -> set[UUID]:
    """Of the given assets, those without a location confirmed by details."""
    if not asset_ids:
        return set()
    rows = await db.scalars(
        select(Asset.id).where(Asset.id.in_(asset_ids), ~located(), details_confirmed(personal))
    )
    return set(rows)


async def similar_confident_ids(
    db: AsyncSession, asset_ids: list[UUID], min_score: float
) -> set[UUID]:
    """Of the given assets, those without a location with a confidently similar located photo."""
    if not asset_ids:
        return set()
    rows = await db.scalars(
        select(Asset.id).where(Asset.id.in_(asset_ids), ~located(), similar_confident(min_score))
    )
    return set(rows)


def _month_start(month: date) -> datetime:
    return datetime(month.year, month.month, 1)


def _next_month(month: date) -> datetime:
    return datetime(month.year + month.month // 12, month.month % 12 + 1, 1)


async def show_counts(
    db: AsyncSession, account: Account, gallery_filter: GalleryFilter
) -> dict[str, int]:
    """How many photos each group of "what to do" has under the other filters, and all of them:
    the numbers of the panel (D-289)."""
    conditions = replace(gallery_filter, show=frozenset()).conditions(account)
    categories: tuple[ShowCategory, ...] = ("todo", "with", "skipped", "not_applicable")
    row = (
        await db.execute(
            select(
                func.count(),
                *(func.count().filter(_show_condition(c)) for c in categories),
            ).where(*conditions)
        )
    ).one()
    return {"all": row[0], **dict(zip(categories, row[1:], strict=True))}


async def month_buckets(
    db: AsyncSession, account: Account, gallery_filter: GalleryFilter
) -> list[tuple[date, list[int]]]:
    """The months with photos in the gallery order (newest first, unless `oldest_first`), each
    with the number of photos of each of its days that has any (in the same order): the gallery
    shows the days as groups and sizes a month before its photos are loaded."""
    day = func.date_trunc("day", Asset.local_taken_at).label("day")
    rows = await db.execute(
        select(day, func.count())
        .where(*gallery_filter.conditions(account))
        .group_by(day)
        .order_by(day.asc() if gallery_filter.oldest_first else day.desc())
    )
    months: list[tuple[date, list[int]]] = []
    for taken, count in rows:
        first = taken.date().replace(day=1)
        if not months or months[-1][0] != first:
            months.append((first, []))
        months[-1][1].append(count)
    return months


def gallery_order(oldest_first: bool = False) -> tuple[Any, ...]:
    """Newest first (or oldest first); the file name breaks ties between photos taken in the
    same second."""
    if oldest_first:
        return (Asset.local_taken_at, Asset.original_file_name, Asset.id)
    return (Asset.local_taken_at.desc(), Asset.original_file_name.desc(), Asset.id.desc())


def month_assets_query(
    account: Account, gallery_filter: GalleryFilter, month: date
) -> Select[Asset]:
    return (
        select(Asset)
        .where(
            *gallery_filter.conditions(account),
            and_(
                Asset.local_taken_at >= _month_start(month),
                Asset.local_taken_at < _next_month(month),
            ),
        )
        .order_by(*gallery_order(gallery_filter.oldest_first))
    )


async def neighbors(
    db: AsyncSession, account: Account, gallery_filter: GalleryFilter, asset: Asset
) -> tuple[UUID | None, UUID | None]:
    """Previous and next asset in the gallery order under the filter: newer and older, or the
    other way round when the gallery shows the oldest first."""
    key = tuple_(Asset.local_taken_at, Asset.original_file_name, Asset.id)
    current = tuple_(
        literal(asset.local_taken_at), literal(asset.original_file_name), literal(asset.id)
    )
    conditions = gallery_filter.conditions(account)
    newer = await db.scalar(
        select(Asset.id)
        .where(*conditions, key > current)
        .order_by(*gallery_order(oldest_first=True))
        .limit(1)
    )
    older = await db.scalar(
        select(Asset.id).where(*conditions, key < current).order_by(*gallery_order()).limit(1)
    )
    return (older, newer) if gallery_filter.oldest_first else (newer, older)


async def camera_options(db: AsyncSession, account: Account) -> list[dict[str, Any]]:
    make = func.coalesce(Asset.camera_make, "")
    model = func.coalesce(Asset.camera_model, "")
    rows = await db.execute(
        select(make, model, func.count())
        .where(Asset.account_id == account.id, Asset.is_trashed.is_(False), locked.shown())
        .group_by(make, model)
        .order_by(func.count().desc())
    )
    return [
        {
            "value": f"{row[0]}{CAMERA_SEPARATOR}{row[1]}",
            "make": row[0],
            "model": row[1],
            "count": row[2],
        }
        for row in rows
    ]


async def album_options(db: AsyncSession, account: Account) -> list[dict[str, Any]]:
    """The albums of the account, with the owner of those shared with it."""
    rows = await db.execute(
        select(Album.id, Album.name, Album.role, Album.owner_name, func.count(AssetAlbum.asset_id))
        .outerjoin(AssetAlbum, AssetAlbum.album_id == Album.id)
        .where(Album.account_id == account.id)
        .group_by(Album.id, Album.name, Album.role, Album.owner_name)
        .order_by(Album.name)
    )
    return [
        {
            "id": row.id,
            "name": row.name,
            "count": row[4],
            "owner": None if row.role == "owner" else (row.owner_name or ""),
        }
        for row in rows
    ]


async def year_options(db: AsyncSession, account: Account) -> list[dict[str, int]]:
    """The years with photos of the account, newest first, with how many: the years of the
    period filter."""
    year = func.extract("year", Asset.local_taken_at).label("year")
    rows = await db.execute(
        select(year, func.count())
        .where(Asset.account_id == account.id, Asset.is_trashed.is_(False), locked.shown())
        .group_by(year)
        .order_by(year.desc())
    )
    return [{"year": int(row[0]), "count": row[1]} for row in rows]


# --- The page "Map" (D-207) ----------------------------------------------------------------------

# A cell of the map is about this many pixels of the screen at the zoom asked: photos closer than
# that are one circle with their number.
MAP_CELL_PX = 60
# The most cells sent at a time (a whole world of photos at a far zoom is a few hundred).
MAP_CELLS_MOST = 5000


@dataclass(frozen=True)
class Bounds:
    south: float
    west: float
    north: float
    east: float

    def condition(self) -> ColumnElement[bool]:
        """The photos inside; across the 180th meridian when west is east of east."""
        lat = Asset.latitude.between(self.south, self.north)
        if self.west <= self.east:
            return and_(lat, Asset.longitude.between(self.west, self.east))
        return and_(lat, or_(Asset.longitude >= self.west, Asset.longitude <= self.east))


@dataclass(frozen=True)
class MapCell:
    latitude: float
    longitude: float
    photos: int
    # The cell of the grid it stands for: the photos of the cell are those inside.
    bounds: Bounds
    # The photo, when it is alone.
    asset_id: UUID | None
    # The newest photo of the cell and the version of its thumbnails: its picture on the map.
    cover_id: UUID
    cover_version: str | None
    # Where the newest photo was taken: its picture stands there, not on the average of the
    # cell, which may be tens of metres away when the photos of the cell are spread.
    cover_latitude: float
    cover_longitude: float


def map_cell_degrees(zoom: float) -> float:
    """The side of a cell at the zoom, in degrees: `MAP_CELL_PX` pixels of a web map (256 px
    tiles), the same along both axes (a little narrower than square away from the equator)."""
    return MAP_CELL_PX * 360 / (256 * 2 ** max(0.0, min(zoom, 22.0)))


async def map_cells(
    db: AsyncSession, account: Account, filter: GalleryFilter, bounds: Bounds, zoom: float
) -> list[MapCell]:
    """The located photos of the filter inside the bounds, gathered into the cells of the zoom:
    where they are on average, how many, and the cell itself."""
    size = map_cell_degrees(zoom)
    row = func.floor(Asset.latitude / size)
    column = func.floor(Asset.longitude / size)

    def newest(column_: Any) -> Any:
        return func.array_agg(aggregate_order_by(column_, Asset.local_taken_at.desc(), Asset.id))[1]

    rows = await db.execute(
        select(
            row.label("row"),
            column.label("column"),
            func.avg(Asset.latitude),
            func.avg(Asset.longitude),
            func.count(),
            newest(Asset.id),
            newest(Asset.thumbhash),
            newest(Asset.latitude),
            newest(Asset.longitude),
        )
        .where(*filter.conditions(account), located(), bounds.condition())
        .group_by(row, column)
        .limit(MAP_CELLS_MOST)
    )
    return [
        MapCell(
            latitude=float(latitude),
            longitude=float(longitude),
            photos=count,
            bounds=Bounds(r * size, c * size, (r + 1) * size, (c + 1) * size),
            asset_id=cover if count == 1 else None,
            cover_id=cover,
            cover_version=version,
            cover_latitude=float(cover_latitude),
            cover_longitude=float(cover_longitude),
        )
        for (
            r,
            c,
            latitude,
            longitude,
            count,
            cover,
            version,
            cover_latitude,
            cover_longitude,
        ) in rows
    ]


async def map_photos(
    db: AsyncSession,
    account: Account,
    filter: GalleryFilter,
    bounds: Bounds,
    offset: int,
    limit: int,
) -> tuple[int, list[Asset]]:
    """The located photos of the filter inside the bounds (a cell), newest first, a page of them,
    and how many there are."""
    where = [*filter.conditions(account), located(), bounds.condition()]
    total = await db.scalar(select(func.count()).select_from(Asset).where(*where))
    found = await db.scalars(
        select(Asset)
        .where(*where)
        .order_by(Asset.local_taken_at.desc(), Asset.id)
        .offset(offset)
        .limit(limit)
    )
    return total or 0, list(found)
