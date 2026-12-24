# SPDX-License-Identifier: AGPL-3.0-or-later
"""Personal settings of an account: simple switches, each a row of `account_setting` holding
{"value": ...}; a setting without a row has its default."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from steward.models import AccountSetting

# Every personal setting and its default.
DEFAULTS: dict[str, Any] = {
    # The gallery shows its own tooltip (name, time taken, camera, size) over a tile, instead of
    # the file name alone.
    "gallery_tooltip": True,
    # A video shown large on a long press plays with its sound; off: muted.
    "video_sound": False,
    # Groups of photos of one view (`steward.view_groups`), by the measure on a family library
    # (D-181, D-182): photos at least this similar are close; a photo with this many close
    # neighbors is a core; close only when each keeps the other among its own neighbors.
    "groups_similarity": 0.47,
    "groups_core_neighbors": 3,
    "groups_mutual": True,
    # The app marks a photo as showing no sign of a place when at least this many photos the user
    # marked are among its neighbors, at least this alike (`steward.view_groups.auto_mark`, D-200).
    "trash_auto": True,
    "trash_auto_marks": 3,
    "trash_auto_similarity": 0.5,
    # Matching details (the `details` module of workers, D-225): a suggestion of similar photos is
    # confirmed when the photo and a photo behind it share at least this many points that fit one
    # geometry. Measured on a family library (2026-11-14, 300 photos with camera GPS against
    # their 20 most similar): from 100 points the place is right within 1 km 95 % of the time,
    # with 50-99 about half the time. Applies when the suggestions are shown.
    "details_confirmed_from": 100,
    # The same for a pair compared with masks (D-248, D-256): points on people, animals or
    # vehicles left out of both photos first. Measured: from 80 such points 2 wrong of 475
    # (without masks, from 100: 32 wrong of 486).
    "details_masked_from": 80,
    # Masks before matching details (D-248): on, and what is left out ("person", "animal",
    # "vehicle"). Vehicles are off by default: they made no wrong "confirmed" in the measure.
    "masks_enabled": True,
    "masks_groups": ["person", "animal"],
    # Similar photos with a confirmed suggestion go before every other module in the card; off:
    # the block stays where the account put it. Within the block the confirmed suggestion is
    # always first.
    "details_first": True,
    # How many of the most similar photos a photo is compared with: when the comparison runs by
    # itself (workers with a GPU only) and when it is started by hand (any worker; on a CPU a
    # comparison takes a couple of seconds).
    "details_candidates_auto": 20,
    "details_candidates_manual": 5,
    # Street-level images near the point in the photo card (`steward.street`, D-244): shown, and
    # so asked from the switched-on sources, only while this is on. Off by default: nothing
    # leaves the server until the user turns it on.
    "street_shown": False,
    # The account's own photos near the point in the photo card, to compare point by point
    # (`steward.nearby`, D-318): the other view of the same place as the street-level images, and
    # never both at once. Nothing leaves the server.
    "nearby_shown": False,
    # How far from the point those photos are looked for, and how many of the ones not compared
    # yet one press compares (a pair takes a fraction of a second on a GPU, seconds on a CPU).
    "nearby_radius_m": 250,
    "nearby_batch": 25,
    # How the app is used (D-253, D-254): "work" — finding and checking places, everything shown;
    # "view" — looking at the library, the tools of the work out of the way (the gallery shows
    # all the photos without the hints, the card the photo first).
    "ui_mode": "work",
    # The filter panel of the gallery (D-289): folded into a strip, in each mode (in "view" by
    # default), and the sections open in it.
    "filter_folded_work": False,
    "filter_folded_view": True,
    "filter_sections": ["todo", "hints", "content"],
    # Sets of filters the account saved (D-289): each {"name", "query"}, the query the address
    # of the gallery with its filters.
    "filter_sets": [],
    # How the gallery shows its photos (D-301): the size of a tile, a step from 0 (smallest) to 4;
    # its shape, square or 4:3; the photo filling the tile, cropped, or fitting in it whole.
    "gallery_tile_size": 3,
    "gallery_tile_shape": "square",
    "gallery_tile_fit": "cover",
    # Places to check (`steward.place_checks`, D-361): a camera that went between the same two
    # places at least this many times is asked about, however slowly. Measured: from 3 a couple
    # of walks besides the mistakes, from 2 every way there and back.
    "check_repeats": 3,
}
# Settings whose change rebuilds the groups.
GROUP_RULE = (
    "groups_similarity",
    "groups_core_neighbors",
    "groups_mutual",
    "trash_auto",
    "trash_auto_marks",
    "trash_auto_similarity",
)


async def get_all(db: AsyncSession, account_id: UUID) -> dict[str, Any]:
    rows = await db.scalars(select(AccountSetting).where(AccountSetting.account_id == account_id))
    stored = {row.key: row.value.get("value") for row in rows if row.key in DEFAULTS}
    # The account chose its mode once it saved one (D-271): until then the app asks.
    return DEFAULTS | stored | {"ui_mode_chosen": "ui_mode" in stored}


async def set_many(db: AsyncSession, account_id: UUID, values: dict[str, Any]) -> dict[str, Any]:
    for key, value in values.items():
        row = await db.get(AccountSetting, (account_id, key))
        if row is None:
            db.add(AccountSetting(account_id=account_id, key=key, value={"value": value}))
        else:
            row.value = {"value": value}
    await db.commit()
    return await get_all(db, account_id)
