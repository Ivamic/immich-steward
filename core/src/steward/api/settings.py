# SPDX-License-Identifier: AGPL-3.0-or-later
"""Personal settings of the signed-in account (`steward.account_settings`)."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from steward import account_settings, jobs, masks, view_groups
from steward.deps import CurrentAccount, DbDep

router = APIRouter(prefix="/settings")

# The sections of the filter panel of the gallery.
FilterSection = Literal["sets", "todo", "hints", "content", "which", "place", "service"]
# The shape of a tile of the gallery, and how the photo sits in it.
TileShape = Literal["square", "4:3"]
TileFit = Literal["cover", "contain"]
# The most similar photos a photo is compared with, at most.
DETAILS_CANDIDATES_MOST = 30
NearbyRadius = Literal[100, 250, 500, 1000]
NearbyBatch = Literal[10, 25, 50]


class FilterSet(BaseModel):
    """A set of filters the account saved: its name and the address of the gallery with them."""

    name: str = Field(min_length=1, max_length=80)
    query: str = Field(max_length=2000, pattern=r"^\?")


class AccountSettings(BaseModel):
    gallery_tooltip: bool
    video_sound: bool
    groups_similarity: float
    groups_core_neighbors: int
    groups_mutual: bool
    trash_auto: bool
    trash_auto_marks: int
    trash_auto_similarity: float
    details_confirmed_from: int
    details_masked_from: int
    masks_enabled: bool
    masks_groups: list[Literal["person", "animal", "vehicle"]]
    details_first: bool
    details_candidates_auto: int
    details_candidates_manual: int
    street_shown: bool
    nearby_shown: bool
    nearby_radius_m: NearbyRadius
    nearby_batch: NearbyBatch
    ui_mode: Literal["work", "view"]
    # Whether the account chose its mode (the first visit asks, D-271): set by saving `ui_mode`.
    ui_mode_chosen: bool
    filter_folded_work: bool
    filter_folded_view: bool
    filter_sections: list[FilterSection]
    filter_sets: list[FilterSet]
    gallery_tile_size: int
    gallery_tile_shape: TileShape
    gallery_tile_fit: TileFit
    check_repeats: int


class AccountSettingsIn(BaseModel):
    """Only the settings given change."""

    gallery_tooltip: bool | None = None
    video_sound: bool | None = None
    groups_similarity: float | None = Field(default=None, ge=0.1, le=0.95)
    groups_core_neighbors: int | None = Field(default=None, ge=1, le=view_groups.NEIGHBORS)
    groups_mutual: bool | None = None
    trash_auto: bool | None = None
    trash_auto_marks: int | None = Field(default=None, ge=1, le=view_groups.NEIGHBORS)
    trash_auto_similarity: float | None = Field(default=None, ge=0.1, le=0.95)
    # Fewer than 8 shared points fit any geometry.
    details_confirmed_from: int | None = Field(default=None, ge=8, le=2000)
    details_masked_from: int | None = Field(default=None, ge=8, le=2000)
    masks_enabled: bool | None = None
    masks_groups: list[Literal["person", "animal", "vehicle"]] | None = Field(
        default=None, max_length=3
    )
    details_first: bool | None = None
    details_candidates_auto: int | None = Field(default=None, ge=1, le=DETAILS_CANDIDATES_MOST)
    details_candidates_manual: int | None = Field(default=None, ge=1, le=DETAILS_CANDIDATES_MOST)
    street_shown: bool | None = None
    nearby_shown: bool | None = None
    nearby_radius_m: NearbyRadius | None = None
    nearby_batch: NearbyBatch | None = None
    ui_mode: Literal["work", "view"] | None = None
    filter_folded_work: bool | None = None
    filter_folded_view: bool | None = None
    filter_sections: list[FilterSection] | None = Field(default=None, max_length=8)
    filter_sets: list[FilterSet] | None = Field(default=None, max_length=50)
    gallery_tile_size: int | None = Field(default=None, ge=0, le=4)
    gallery_tile_shape: TileShape | None = None
    gallery_tile_fit: TileFit | None = None
    check_repeats: int | None = Field(default=None, ge=2, le=10)


@router.get("")
async def get_settings(account: CurrentAccount, db: DbDep) -> AccountSettings:
    return AccountSettings(**await account_settings.get_all(db, account.id))


@router.put("")
async def set_settings(
    body: AccountSettingsIn, account: CurrentAccount, db: DbDep
) -> AccountSettings:
    values = body.model_dump(exclude_none=True)
    if "masks_groups" in values:
        values["masks_groups"] = list(dict.fromkeys(values["masks_groups"]))
    before = await account_settings.get_all(db, account.id)
    after = await account_settings.set_many(db, account.id, values)
    if any(before[key] != after[key] for key in account_settings.GROUP_RULE):
        await jobs.enqueue(db, view_groups.JOB_KIND, account.id, {"rebuild": True})
    return AccountSettings(**after)


@router.get("/masks")
async def masks_state(account: CurrentAccount, db: DbDep) -> dict[str, int]:
    """Comparisons of details not made with the masks of the settings yet: they are compared
    again by themselves (or only take the new key), so the settings can say it is under way."""
    return {"pending": await masks.pending(db, account.id)}
