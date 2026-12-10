# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user's word on how exact the location of a photo is (D-321), kept in `Asset.place_mark`:
known only to the "country", the "region", the "city" or the "district"; None: exact. Nothing
of it goes to Immich, which keeps the point as it is.

A photo with a rough place is no reference for the place of another where the point itself
matters (similar photos, matching details, own photos nearby). For the time it still says where
the day went: "Nearby in time" and the Day take it with the circle of its level.
"""

from typing import Literal, get_args

from steward.models import Asset

PlaceMark = Literal["country", "region", "city", "district"]
PLACE_MARKS: tuple[PlaceMark, ...] = get_args(PlaceMark)
# How far the place may be from the point, by the level.
RADIUS_M: dict[PlaceMark, float] = {
    "country": 300_000.0,
    "region": 100_000.0,
    "city": 10_000.0,
    "district": 2_000.0,
}


def place_mark_of(asset: Asset) -> PlaceMark | None:
    mark = asset.place_mark
    return mark if mark in PLACE_MARKS else None


def radius_of(mark: str | None) -> float:
    """The circle of the level, 0 for an exact place."""
    return RADIUS_M[mark] if mark in PLACE_MARKS else 0.0
