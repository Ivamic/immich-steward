# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user's word on the date a photo was taken (D-320), kept in `Asset.date_mark`: "wrong", or
right only to the "day", "month" or "year". Nothing goes to Immich by itself.

The date can also be set right (D-335): then the mark says how exact the date set is ("exact",
to the "hour", the "day", the "month" or the "year"), `Asset.local_taken_at` is that date and
`Asset.clock_zone` is `camera_clock.FIXED` (the sync keeps both); the clock and zone before are
kept to put back. A date set to the day, month or year keeps the time of day of the clock, so
the photos set together stay in their order.

A photo with a mark is no neighbor in time of another: not in "Nearby in time" (its own
suggestions included), not in the "nearby" mark of the gallery, not on the way of the Day; one
whose date was set exact is again. One right to the day (or the hour) is still of its day: the
Day shows it apart, at no time of it.
"""

from datetime import datetime, time
from typing import Literal, get_args

from sqlalchemy import ColumnElement, or_

from steward import camera_clock
from steward.errors import ApiError
from steward.models import Asset

DateMark = Literal["wrong", "exact", "hour", "day", "month", "year"]
DATE_MARKS: tuple[DateMark, ...] = get_args(DateMark)
DAY_MARK: DateMark = "day"
# A date set right with these is a time of the day as any.
EXACT: DateMark = "exact"
# Of its day, at no time of it: shown apart on the Day.
OF_THE_DAY: tuple[DateMark, ...] = ("hour", "day")
# Only with a date set right.
FIXED_ONLY: tuple[DateMark, ...] = ("exact", "hour")


def date_mark_of(asset: Asset) -> DateMark | None:
    mark = asset.date_mark
    return mark if mark in DATE_MARKS else None


def is_timed(mark: str | None) -> bool:
    """The photo has a time of the day to lie by: no mark, or a date set right exactly."""
    return mark is None or mark == EXACT


def timed() -> ColumnElement[bool]:
    """`is_timed` in SQL."""
    return or_(Asset.date_mark.is_(None), Asset.date_mark == EXACT)


def is_fixed(asset: Asset) -> bool:
    return asset.clock_zone == camera_clock.FIXED


def fixed_at(asset: Asset) -> datetime | None:
    """The date set right, None when it is not."""
    return asset.local_taken_at if is_fixed(asset) else None


def _laid(at: datetime, mark: DateMark, clock: datetime | None) -> datetime:
    """The date typed, as exact as the mark says; the time of day of the clock for a date only."""
    if mark in ("exact", "hour"):
        return at.replace(microsecond=0)
    on = at.date()
    if mark == "month":
        on = on.replace(day=1)
    elif mark == "year":
        on = on.replace(month=1, day=1)
    return datetime.combine(on, clock.time() if clock else time())


def set_mark(asset: Asset, mark: DateMark | None, at: datetime | None) -> None:
    """Marks the date (`at` None) or sets it right (`at` given, `mark` how exact); a date set
    right before is put back when no date is given."""
    if at is not None:
        if mark is None or mark == "wrong":
            raise ApiError(422, "date_fixed_needs_precision")
        if not is_fixed(asset):
            asset.date_fixed_from = asset.local_taken_at
            asset.date_fixed_zone = asset.clock_zone
            asset.clock_zone = camera_clock.FIXED
        asset.local_taken_at = _laid(at.replace(tzinfo=None), mark, asset.date_fixed_from)
    else:
        if mark in FIXED_ONLY:
            raise ApiError(422, "date_fixed_needs_date")
        if is_fixed(asset):
            asset.local_taken_at = asset.date_fixed_from or asset.immich_local_at
            asset.clock_zone = asset.date_fixed_zone
            asset.date_fixed_from = None
            asset.date_fixed_zone = None
    asset.date_mark = mark
