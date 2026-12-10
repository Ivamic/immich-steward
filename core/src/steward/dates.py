# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user's word on the date a photo was taken (D-320), kept in `Asset.date_mark`: "wrong", or
right only to the "day", "month" or "year". Nothing goes to Immich.

A photo with a mark is no neighbor in time of another: not in "Nearby in time" (its own
suggestions included), not in the "nearby" mark of the gallery, not on the way of the Day. One
right to the day is still of its day: the Day shows it apart, at no time of it.
"""

from typing import Literal, get_args

from steward.models import Asset

DateMark = Literal["wrong", "day", "month", "year"]
DATE_MARKS: tuple[DateMark, ...] = get_args(DateMark)
DAY_MARK: DateMark = "day"


def date_mark_of(asset: Asset) -> DateMark | None:
    mark = asset.date_mark
    return mark if mark in DATE_MARKS else None
