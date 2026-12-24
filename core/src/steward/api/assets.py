# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gallery API: month buckets, assets, filter options and images proxied from Immich."""

import asyncio
import gzip
import json
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from steward import (
    account_settings,
    clocks,
    details,
    directions,
    embeddings,
    locations,
    locked,
    masks,
    module_display,
    partners,
    rotation,
    time_fix,
    time_write,
    view_groups,
    worker_queue,
)
from steward.albums import WRITE_ROLES
from steward.config import Settings
from steward.dates import DateMark, date_mark_of, is_fixed, set_mark
from steward.deps import (
    CurrentAccount,
    DbDep,
    ImmichFactoryDep,
    SecretBoxDep,
    SettingsDep,
    get_secret_box,
)
from steward.errors import ApiError
from steward.gallery import (
    ANY_MODULE,
    EQUIRECTANGULAR,
    Bounds,
    GalleryFilter,
    NearbyLevel,
    Orientation,
    ShowCategory,
    TypeFilter,
    album_options,
    camera_options,
    details_confirmed_ids,
    gallery_order,
    geoclip_confident_ids,
    heatmap_cells,
    heatmap_version,
    inclusion,
    map_cells,
    map_photos,
    month_assets_query,
    month_buckets,
    nearby_levels,
    neighbors,
    own_periods,
    presence,
    show_counts,
    similar_confident_ids,
    stack_counts,
    year_options,
)
from steward.images import TURNS, UnreadableImage, turned
from steward.immich import (
    ImmichAuthError,
    ImmichClient,
    ImmichError,
    ImmichPermissionError,
    ImmichUnreachableError,
)
from steward.immich.compat import EDIT_PERMISSIONS
from steward.immich.thumbnails import CLIENT_GONE, Abandoned, ThumbnailFetcher, ThumbnailSize
from steward.immich.videos import VideoStreamer
from steward.models import (
    Account,
    Album,
    Asset,
    AssetAlbum,
    AssetObjects,
    DetailMatch,
    Job,
    LocationChange,
    ModuleRun,
    TimeWrite,
)
from steward.modules import (
    MODULES,
    REMOTE_MODULES,
    SUGGESTING_MODULES,
    ModuleContext,
    RemoteModule,
    similar,
)
from steward.modules.time_neighbors import camera_value
from steward.place_marks import PlaceMark, place_mark_of

router = APIRouter(prefix="/assets")

# Locations saved in the browser and not sent yet, passed with a request for suggestions; a
# batch of chosen photos may be large.
MAX_PENDING = 2000

# Thumbnails change only when the asset changes in Immich; the ETag covers that.
IMAGE_CACHE_CONTROL = "private, max-age=604800"
# Images of a locked photo: the browser keeps no copy.
LOCKED_CACHE_CONTROL = "no-store"


# The archive and the locked folder in the address: "false" / "true" (with the timeline), "with",
# or "only" (`gallery.inclusion`).
InclusionParam = Annotated[str, Query(pattern="^(false|true|off|with|only)$")]
# A mark in the address (`gallery.presence`): "false", "true" (older links: "only"), "only" or
# "without".
PresenceParam = Annotated[str, Query(pattern="^(false|true|only|without)$")]
# The album in the address: an album of the account, or "none" (in no album).
AlbumParam = Annotated[UUID | Literal["none"] | None, Query()]


async def gallery_filter(
    settings: SettingsDep,
    account: CurrentAccount,
    db: DbDep,
    show: Annotated[list[ShowCategory] | None, Query()] = None,
    type: TypeFilter = "all",
    camera: Annotated[list[str] | None, Query()] = None,
    album: AlbumParam = None,
    date_from: date | None = None,
    date_to: date | None = None,
    orientation: Annotated[list[Orientation] | None, Query()] = None,
    archived: InclusionParam = "false",
    locked_folder: InclusionParam = "false",
    hinted: PresenceParam = "false",
    geoclip_confident: PresenceParam = "false",
    similar_confident: PresenceParam = "false",
    details_confirmed: PresenceParam = "false",
    nearby: PresenceParam = "false",
    little_background: PresenceParam = "false",
    people: PresenceParam = "false",
    animals: PresenceParam = "false",
    vehicles: PresenceParam = "false",
    stacked: PresenceParam = "false",
    spherical: PresenceParam = "false",
    live: PresenceParam = "false",
    date_marked: PresenceParam = "false",
    place_marked: PresenceParam = "false",
    failed: PresenceParam = "false",
    failed_module: Annotated[str | None, Query(max_length=32)] = None,
    failure: Annotated[str | None, Query(max_length=32)] = None,
    order: Literal["newest", "oldest"] = "newest",
    stacks: Literal["all", "one"] = "all",
) -> GalleryFilter:
    given = {
        "hinted": hinted,
        "geoclip_confident": geoclip_confident,
        "similar_confident": similar_confident,
        "details_confirmed": details_confirmed,
        "nearby": nearby,
        "little_background": little_background,
        "people": people,
        "animals": animals,
        "vehicles": vehicles,
        "stacked": stacked,
        "spherical": spherical,
        "live": live,
        "date_marked": date_marked,
        "place_marked": place_marked,
        # A module named alone: its failed runs only, as older links say.
        "failed": "only" if failed_module and failed == "false" else failed,
    }
    marks = {name: mode for name, value in given.items() if (mode := presence(value))}
    # From how many shared details a suggestion is confirmed is a personal setting, as the
    # groups that leave next to no background.
    personal = await account_settings.get_all(db, account.id)
    return GalleryFilter(
        show=frozenset(show or ()),
        type=type,
        cameras=frozenset(camera or ()),
        album_id=album,
        date_from=date_from,
        date_to=date_to,
        orientations=frozenset(orientation or ()),
        archive=inclusion(archived),
        locked_folder=inclusion(locked_folder),
        marks=marks,
        geoclip_from=settings.geoclip_confident_from,
        similar_from=settings.similar_confident_from,
        personal=personal,
        nearby_minutes=settings.time_neighbors_nearby_minutes,
        clock_periods=await own_periods(db, [account.id]),
        failed_module=failed_module or ANY_MODULE,
        failure=failure if failed_module else None,
        oldest_first=order == "oldest",
        stacks_one=stacks == "one",
    )


FilterDep = Annotated[GalleryFilter, Depends(gallery_filter)]


def map_filter(
    type: TypeFilter = "all",
    camera: Annotated[list[str] | None, Query()] = None,
    album: AlbumParam = None,
    date_from: date | None = None,
    date_to: date | None = None,
    orientation: Annotated[list[Orientation] | None, Query()] = None,
    archived: InclusionParam = "false",
    locked_folder: InclusionParam = "false",
    people: PresenceParam = "false",
    animals: PresenceParam = "false",
    vehicles: PresenceParam = "false",
    stacked: PresenceParam = "false",
    spherical: PresenceParam = "false",
    live: PresenceParam = "false",
    date_marked: PresenceParam = "false",
    place_marked: PresenceParam = "false",
) -> GalleryFilter:
    """The filters of the gallery that mean something for photos with a location (D-207, D-289):
    what to show, the hints and the failed runs are about photos without one, the little
    background about the groups."""
    given = {
        "people": people,
        "animals": animals,
        "vehicles": vehicles,
        "stacked": stacked,
        "spherical": spherical,
        "live": live,
        "date_marked": date_marked,
        "place_marked": place_marked,
    }
    return GalleryFilter(
        type=type,
        cameras=frozenset(camera or ()),
        album_id=album,
        date_from=date_from,
        date_to=date_to,
        orientations=frozenset(orientation or ()),
        archive=inclusion(archived),
        locked_folder=inclusion(locked_folder),
        marks={name: mode for name, value in given.items() if (mode := presence(value))},
    )


MapFilterDep = Annotated[GalleryFilter, Depends(map_filter)]


def map_bounds(
    south: float = Query(ge=-90, le=90),
    west: float = Query(ge=-180, le=180),
    north: float = Query(ge=-90, le=90),
    east: float = Query(ge=-180, le=180),
) -> Bounds:
    return Bounds(south=south, west=west, north=north, east=east)


BoundsDep = Annotated[Bounds, Depends(map_bounds)]


class MonthBucket(BaseModel):
    month: str  # YYYY-MM
    count: int
    # Photos of each day of the month that has any, newest first (the groups of the gallery).
    days: list[int]


def is_spherical(asset: Asset) -> bool:
    """A 360 degree photo: Immich read an equirectangular projection from its metadata."""
    return (asset.projection or "").upper() == EQUIRECTANGULAR


class AssetItem(BaseModel):
    id: UUID
    local_taken_at: datetime
    type: str
    file_name: str
    has_location: bool
    # No location yet, but GeoCLIP places the photo confidently.
    geoclip_confident: bool = False
    # No location yet, but a photo with one is confidently similar (`similar_hints`).
    similar_confident: bool = False
    # No location yet, but a photo with one shares enough details with it (`details`).
    details_confirmed: bool = False
    # No location yet, but a photo taken close in time has one: by the same camera or another.
    nearby: NearbyLevel | None = None
    # As Immich shows the photo: turned by its EXIF orientation, and after its edits.
    width: int | None
    height: int | None
    # How long a video plays, in seconds; None for a photo.
    duration_s: float | None = None
    # A Live Photo: it has a short video part.
    live: bool = False
    # A 360 degree photo (equirectangular projection).
    spherical: bool = False
    # For the tooltip of the tile.
    camera_make: str | None = None
    camera_model: str | None = None
    # Changes with the thumbnails (photo rotated or edited in Immich): for their addresses.
    version: str | None = None
    # In the Immich locked folder (shown only while it is open).
    locked: bool = False
    # In an Immich stack (D-312); with the stacks shown as one photo, how many photos of the
    # filter this one stands for (None: stacks shown photo by photo).
    stacked: bool = False
    stack_count: int | None = None
    # The user's word on its date (D-320): wrong, or right only to the day, month or year.
    date_mark: DateMark | None = None
    # The user's word on how exact its location is (D-321): known only to the country, region,
    # city or district.
    place_mark: PlaceMark | None = None

    @classmethod
    def of(
        cls,
        asset: Asset,
        geoclip_confident: bool = False,
        nearby: NearbyLevel | None = None,
        similar_confident: bool = False,
        details_confirmed: bool = False,
    ) -> "AssetItem":
        return cls(
            details_confirmed=details_confirmed,
            geoclip_confident=geoclip_confident,
            similar_confident=similar_confident,
            nearby=nearby,
            id=asset.id,
            local_taken_at=asset.local_taken_at,
            type=asset.type,
            file_name=asset.original_file_name,
            has_location=asset.latitude is not None,
            width=asset.width,
            height=asset.height,
            duration_s=asset.duration_s,
            live=asset.live_video_id is not None,
            spherical=is_spherical(asset),
            camera_make=asset.camera_make,
            camera_model=asset.camera_model,
            version=asset.thumbhash,
            locked=asset.visibility == "locked",
            stacked=asset.stack_id is not None,
            date_mark=date_mark_of(asset),
            place_mark=place_mark_of(asset) if asset.latitude is not None else None,
        )


class LocationChangeItem(BaseModel):
    id: UUID
    created_at: datetime
    latitude: float
    longitude: float
    prev_latitude: float | None
    prev_longitude: float | None
    source: str
    status: Literal["applied", "undone", "cleared"]

    @classmethod
    def of(cls, change: LocationChange) -> "LocationChangeItem":
        return cls(
            id=change.id,
            created_at=change.created_at,
            latitude=change.latitude,
            longitude=change.longitude,
            prev_latitude=change.prev_latitude,
            prev_longitude=change.prev_longitude,
            source=change.source,
            status=change.status,
        )


class AlbumRef(BaseModel):
    id: UUID
    name: str
    # The photo can be taken out of it here (own album, or shared with the editor role).
    can_change_photos: bool


class DirectionIn(BaseModel):
    """Which way the camera looked: degrees clockwise from true north, give or take `accuracy`."""

    heading: float = Field(ge=0, lt=360)
    accuracy: float = Field(ge=1, le=180)
    source: Literal["street", "street_match"]
    # The street-level image it was taken from, "mapillary:123".
    source_ref: str | None = Field(default=None, max_length=100)


class DirectionOut(BaseModel):
    heading: float
    accuracy: float
    source: str
    source_ref: str | None


class AssetDetail(BaseModel):
    id: UUID
    type: str
    file_name: str
    local_taken_at: datetime
    taken_at: datetime | None
    time_zone: str | None
    # The time Immich shows when it is not the camera clock: moved to the zone of the location
    # (D-322).
    immich_local_at: datetime | None = None
    # The shift of the camera clock Steward wrote in Immich (D-322, 3b), and the write, to undo
    # it from the card.
    written_shift_s: int | None = None
    time_write_id: UUID | None = None
    camera_make: str | None
    camera_model: str | None
    lens_model: str | None
    width: int | None
    height: int | None
    # A 360 degree photo (equirectangular projection): the card shows it as a sphere.
    spherical: bool = False
    # A Live Photo: its moving part plays from `/assets/{id}/video` (D-311).
    live: bool = False
    latitude: float | None
    longitude: float | None
    city: str | None
    state: str | None
    country: str | None
    review_status: str
    # The owner's word on its date (D-320): wrong, or right only to the day, month or year.
    date_mark: DateMark | None = None
    # The date set right by the owner (D-335): the clock it had before (the date is
    # `local_taken_at`, `date_mark` how exact). None: not set.
    date_fixed_from: datetime | None = None
    # It can be written in Immich (to the day or better, a photo, not there yet).
    date_fixed_writable: bool = False
    # How exact its location is, as the owner said (D-321); None: exact.
    place_mark: PlaceMark | None = None
    albums: list[AlbumRef]
    # Newest first.
    location_history: list[LocationChangeItem]
    # There is an applied change to undo.
    can_undo: bool
    # Neighbors in the gallery order under the filter passed with the request.
    previous_id: UUID | None
    next_id: UUID | None
    # The photo in the Immich web UI.
    immich_url: str | None = None
    # Changes with the thumbnails (photo rotated or edited in Immich): for their addresses.
    version: str | None = None
    # In the Immich locked folder (reached only while it is open).
    locked: bool = False
    # In the archive of Immich: "Show in the timeline" takes the archive in (D-254).
    archived: bool = False
    # What is in the photo (the module `objects`, D-248): the groups found with their share of
    # the photo, and whether next to nothing else is (under the groups of the settings); None:
    # not looked at yet.
    objects: dict[str, Any] | None = None
    little_background: bool = False
    # Which way the camera looked, as the app keeps it (D-245); None: not known.
    direction: DirectionOut | None = None
    # A partner's photo (D-269): the name of whose it is. Only to look at: nothing of it can be
    # changed, and what is the partner's own (albums, history, the gallery around it) is left out.
    partner: str | None = None
    # The photos of its Immich stack, this one too, the one Immich shows first (D-312); empty:
    # in no stack.
    stack: list["StackFrame"] = Field(default_factory=list)


class StackFrame(BaseModel):
    id: UUID
    file_name: str
    version: str | None
    has_location: bool
    # The photo Immich shows for the stack.
    primary: bool


class ReviewUpdate(BaseModel):
    status: Literal["new", "skipped", "not_applicable"]


class LocationUpdate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    # Which way the camera looked from there, kept with the location (not written to Immich).
    direction: DirectionIn | None = None
    # How exact the point is (D-321), kept in Steward only; None: exact.
    place_mark: PlaceMark | None = None
    # Set on the way of the Day ("Set here"): so its history says, and the Day offers to set it
    # again once the clocks change (D-328); or on a track of the Day (D-329). None: by hand.
    via: Literal["day_way", "day_track"] | None = None


class RegionIn(BaseModel):
    """A part of the photo as shares of its width and height (FR-35)."""

    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def inside(self) -> "RegionIn":
        if self.x + self.w > 1 + 1e-6 or self.y + self.h > 1 + 1e-6:
            raise ValueError("the region must lie inside the photo")
        return self


class CandidateItem(BaseModel):
    rank: int  # 1-based, within the module
    latitude: float
    longitude: float
    score: float
    radius_m: float | None
    kind: str
    evidence: dict[str, Any]
    # weak: shown folded ("probably only the region is right"); confident: marked in the list.
    tier: Literal["weak", "normal", "confident"] = "normal"


def _thresholds(module_id: str, settings: Settings) -> tuple[float, float, float]:
    """Display minimum, "weak" below, "confident" from: each module has its own score scale."""
    if module_id == similar.MODULE_ID:
        return (
            settings.similar_min_confidence,
            settings.similar_weak_below,
            settings.similar_confident_from,
        )
    return (
        settings.geoclip_min_confidence,
        settings.geoclip_weak_below,
        settings.geoclip_confident_from,
    )


def _tier(
    score: float, weak_below: float, confident_from: float
) -> Literal["weak", "normal", "confident"]:
    if score < weak_below:
        return "weak"
    if score >= confident_from:
        return "confident"
    return "normal"


class TrackPointItem(BaseModel):
    asset_id: UUID
    latitude: float
    longitude: float
    local_taken_at: datetime
    delta_s: float
    file_name: str
    camera: str
    same_camera: bool
    estimated: bool
    role: Literal["before", "after"] | None
    version: str | None = None
    # A partner's photo: whose (D-269).
    partner: str | None = None
    # A photo of the locked folder, while it is closed: no name, a lock instead of the preview.
    locked: bool = False
    # How far off its camera's clock is (D-319): already in `local_taken_at` and `delta_s`.
    shift_s: int = 0
    # Its location is known only roughly (D-321).
    place_mark: PlaceMark | None = None


class CameraCountItem(BaseModel):
    value: str
    label: str
    count: int
    same_camera: bool
    excluded: bool


class DetailsState(BaseModel):
    """The comparison of the photo with its most similar photos, point by point (`details`)."""

    # Of the latest comparison; not_run: the photo was never compared.
    status: Literal["not_run", "queued", "running", "done", "failed"]
    # A worker that compares details has contacted the core recently.
    worker_available: bool
    # Queued: comparisons a worker takes before this one.
    queue_position: int | None = None
    # Queued by hand: it goes before the comparisons the app queued itself. One of those can
    # be moved ahead by asking for the comparison in the card.
    urgent: bool = False


class ModuleSuggestions(BaseModel):
    module: str
    version: str
    color: str
    shape: str
    candidates: list[CandidateItem]
    track: list[TrackPointItem]
    cameras: list[CameraCountItem]
    note: str | None
    # How far off the clock of the photo's camera is, as the account set it (D-319; core
    # modules that take the time: "Nearby in time").
    shift_s: int = 0
    # ready: computed now (core modules) or a finished run; not_run: never run on this photo.
    status: Literal["ready", "not_run", "queued", "running", "done", "failed"] = "ready"
    # Run by workers: can be started (again) from the card.
    runnable: bool = False
    # A worker that runs the module has contacted the core recently.
    worker_available: bool = True
    error: str | None = None
    # Why the latest run failed (`worker_queue.FAILURE_CODES`).
    error_code: str | None = None
    finished_at: datetime | None = None
    # Queued runs: jobs of the module a worker takes before this one.
    queue_position: int | None = None
    # Background runs of the module are paused (a run by hand still goes).
    paused: bool = False
    # A worker of the module is downloading or loading its model: the next run takes longer.
    worker_loading: bool = False
    # Tells the block apart: the module id, or "<module>:region" for its run on a part.
    key: str = ""
    # The part of the photo of a run on a part (FR-35).
    region: RegionIn | None = None
    # The run was on the photo turned this many degrees clockwise.
    turn: int = 0
    # The account hides the module in the card (`module_display`); it still runs.
    hidden: bool = False
    # Similar photos, on the whole photo: its suggestions can be confirmed by details.
    details: DetailsState | None = None


class RunRequest(BaseModel):
    # None: the whole photo.
    region: RegionIn | None = None
    # The photo as the user turned it, clockwise; the region is on the turned photo.
    turn: Literal[0, 90, 180, 270] = 0


class CameraOption(BaseModel):
    value: str
    make: str
    model: str
    count: int


class AlbumOption(BaseModel):
    id: UUID
    name: str
    count: int
    # The owner of an album shared with the account ("" when Immich did not say); None: its own.
    owner: str | None = None


class YearOption(BaseModel):
    year: int
    count: int


class FilterOptions(BaseModel):
    cameras: list[CameraOption]
    albums: list[AlbumOption]
    years: list[YearOption]
    # Modules whose failed runs the gallery can show (`failed_module`, also `ANY_MODULE`).
    failed_modules: list[str]
    # How close in time a located photo makes another one "nearby" (the `nearby` filter).
    nearby_minutes: float
    # The key may read the Immich stacks (stack.read): the filter "Immich stacks" means something.
    stacks_readable: bool


@router.get("/months")
async def months(account: CurrentAccount, db: DbDep, filters: FilterDep) -> list[MonthBucket]:
    buckets = await month_buckets(db, account, filters)
    return [
        MonthBucket(month=f"{month:%Y-%m}", count=sum(days), days=days) for month, days in buckets
    ]


class ShowCounts(BaseModel):
    """Photos of each group of "what to do" under the other filters, and all of them."""

    all: int
    todo: int
    with_: int = Field(alias="with")
    skipped: int
    not_applicable: int

    model_config = {"populate_by_name": True, "serialize_by_alias": True}


@router.get("/counts")
async def counts(account: CurrentAccount, db: DbDep, filters: FilterDep) -> ShowCounts:
    return ShowCounts.model_validate(await show_counts(db, account, filters))


@router.get("")
async def list_month(
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
    month: Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")],
) -> list[AssetItem]:
    first_day = date.fromisoformat(f"{month}-01")
    assets = list(await db.scalars(month_assets_query(account, filters, first_day)))
    confident = await geoclip_confident_ids(
        db, [a.id for a in assets], settings.geoclip_confident_from
    )
    nearby = await nearby_levels(db, [a.id for a in assets], settings.time_neighbors_nearby_minutes)
    similar = await similar_confident_ids(
        db, [a.id for a in assets], settings.similar_confident_from
    )
    personal = await account_settings.get_all(db, account.id)
    confirmed = await details_confirmed_ids(db, [a.id for a in assets], personal)
    counts = (
        await stack_counts(db, account, filters, {a.stack_id for a in assets if a.stack_id})
        if filters.stacks_one
        else {}
    )
    items = [
        AssetItem.of(
            asset,
            asset.id in confident,
            nearby.get(asset.id),
            asset.id in similar,
            asset.id in confirmed,
        )
        for asset in assets
    ]
    for item, asset in zip(items, assets, strict=True):
        if asset.stack_id in counts:
            item.stack_count = counts[asset.stack_id]
    return items


class MapBounds(BaseModel):
    south: float
    west: float
    north: float
    east: float


class MapCellOut(BaseModel):
    latitude: float
    longitude: float
    photos: int
    bounds: MapBounds
    # The photo, when it is alone in its cell.
    asset_id: UUID | None
    # The newest photo of the cell, for its picture on the map close up, and where it was taken
    # (the picture stands there).
    cover_id: UUID
    cover_version: str | None
    cover_latitude: float
    cover_longitude: float


class MapCells(BaseModel):
    cells: list[MapCellOut]
    # Photos in them.
    photos: int


class MapPhotos(BaseModel):
    total: int
    photos: list[AssetItem]


@router.get("/map/cells")
async def map_cells_of(
    account: CurrentAccount,
    db: DbDep,
    filter: MapFilterDep,
    bounds: BoundsDep,
    zoom: float = Query(ge=0, le=24),
) -> MapCells:
    """The photos with a location inside the bounds, gathered by the zoom (D-207)."""
    cells = await map_cells(db, account, filter, bounds, zoom)
    return MapCells(
        cells=[
            MapCellOut(
                latitude=c.latitude,
                longitude=c.longitude,
                photos=c.photos,
                bounds=MapBounds(**asdict(c.bounds)),
                asset_id=c.asset_id,
                cover_id=c.cover_id,
                cover_version=c.cover_version,
                cover_latitude=c.cover_latitude,
                cover_longitude=c.cover_longitude,
            )
            for c in cells
        ],
        photos=sum(c.photos for c in cells),
    )


@router.get("/map/photos")
async def map_photos_of(
    account: CurrentAccount,
    db: DbDep,
    filter: MapFilterDep,
    bounds: BoundsDep,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=120, ge=1, le=500),
) -> MapPhotos:
    """The photos of a place of the map (a cell), newest first."""
    total, found = await map_photos(db, account, filter, bounds, offset, limit)
    return MapPhotos(total=total, photos=[AssetItem.of(asset) for asset in found])


@router.get("/heatmap")
async def heatmap(
    account: CurrentAccount,
    db: DbDep,
    level: Literal["coarse", "fine"] = "coarse",
    if_none_match: Annotated[str | None, Header()] = None,
    accept_encoding: Annotated[str | None, Header()] = None,
) -> Response:
    """Where the photos with a location are, for the heat map over the map (D-155): a flat list
    of latitude, longitude and number of photos per cell, of about 100 m (`coarse`) or 11 m
    (`fine`, for a close look). The browser keeps it and asks again with the ETag, which changes
    whenever a location does."""
    etag = f'"{level}-{await heatmap_version(db, account)}"'
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if if_none_match == etag:
        return Response(status_code=304, headers=headers)
    body = json.dumps(await heatmap_cells(db, account, level), separators=(",", ":")).encode()
    if "gzip" in (accept_encoding or ""):
        body = gzip.compress(body, compresslevel=6)
        headers |= {"Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
    return Response(body, media_type="application/json", headers=headers)


@router.get("/filter-options")
async def filter_options(
    account: CurrentAccount, db: DbDep, settings: SettingsDep
) -> FilterOptions:
    return FilterOptions(
        cameras=[CameraOption(**row) for row in await camera_options(db, account)],
        albums=[AlbumOption(**row) for row in await album_options(db, account)],
        years=[YearOption(**row) for row in await year_options(db, account)],
        failed_modules=list(REMOTE_MODULES),
        nearby_minutes=settings.time_neighbors_nearby_minutes,
        stacks_readable=account.stacks_readable,
    )


class DetailPair(BaseModel):
    """How two photos match point by point."""

    matches: int
    inliers: int
    # x, y in the photo and x, y in the other photo, 0..1 of the sides of the previews.
    lines: list[tuple[float, float, float, float]]
    # People, animals or vehicles were left out of both photos first (D-248); None: no masks.
    masked: bool | None = None


@router.get("/{asset_id}/details/{other_id}")
async def detail_pair(
    asset_id: UUID, other_id: UUID, account: CurrentAccount, db: DbDep
) -> DetailPair:
    """The points the photo shares with another photo it was compared with, for drawing them."""
    asset = await _own_asset(db, account, asset_id)
    other = await _own_asset(db, account, other_id)
    found = await db.get(DetailMatch, (asset.id, other.id))
    if found is not None:
        lines = [(a, b, c, d) for a, b, c, d in found.lines]
    else:
        # Compared the other way round: the same pairs, seen from the other photo.
        found = await db.get(DetailMatch, (other.id, asset.id))
        if found is None:
            raise ApiError(404, "details_not_compared")
        lines = [(c, d, a, b) for a, b, c, d in found.lines]
    return DetailPair(
        matches=found.matches, inliers=found.inliers, lines=lines, masked=found.masked
    )


@router.get("/{asset_id}/mask.png")
async def mask_picture(
    asset_id: UUID,
    account: CurrentAccount,
    db: DbDep,
    groups: Annotated[list[Literal["person", "animal", "vehicle"]] | None, Query()] = None,
) -> Response:
    """The masks of the photo (the groups asked for; else those of the settings) as a half
    transparent picture to lay over it, the size of the label map (96 px long). Also of a
    partner's photo, shown beside the account's own with the details they share."""
    asset = await _readable_asset(db, account, asset_id)
    found = await db.get(AssetObjects, asset.id)
    if found is None:
        raise ApiError(404, "objects_not_found")
    chosen = list(groups or masks.shown_groups(await account_settings.get_all(db, account.id)))
    png = await asyncio.to_thread(masks.picture, found.labels, chosen)
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=600"})


@router.post("/{asset_id}/details/again")
async def compare_again(
    asset_id: UUID, account: CurrentAccount, db: DbDep, settings: SettingsDep
) -> list[ModuleSuggestions]:
    """Forgets the comparisons of the photo and compares it again now, with the masks of the
    settings (D-250)."""
    asset = await _own_asset(db, account, asset_id)
    personal = await account_settings.get_all(db, account.id)
    await details.again(db, asset, settings, personal["details_candidates_manual"])
    return await _suggestions(db, account, asset, settings, frozenset(), False)


async def _own_asset(db: DbDep, account: CurrentAccount, asset_id: UUID) -> Asset:
    asset = await db.get(Asset, asset_id)
    if asset is None or asset.account_id != account.id:
        raise ApiError(404, "asset_not_found")
    await locked.check_shown(db, asset)
    return asset


async def _readable_asset(db: DbDep, account: CurrentAccount, asset_id: UUID) -> Asset:
    """The account's photo, or a partner's it takes suggestions from (to show it beside them)."""
    asset = await db.get(Asset, asset_id)
    if asset is not None and asset.account_id != account.id:
        if not await partners.may_read(db, account.id, asset):
            raise ApiError(404, "asset_not_found")
        return asset
    return await _own_asset(db, account, asset_id)


async def _detail(
    db: DbDep, account: CurrentAccount, asset: Asset, filters: GalleryFilter, settings: Settings
) -> AssetDetail:
    albums = await db.scalars(
        select(Album)
        .join(AssetAlbum, AssetAlbum.album_id == Album.id)
        .where(AssetAlbum.asset_id == asset.id)
        .order_by(Album.name)
    )
    previous_id, next_id = await neighbors(db, account, filters, asset)
    history = await locations.history(db, asset)
    last_applied = next((c for c in history if c.status == "applied"), None)
    direction = await directions.get(db, asset.id)
    found = await db.get(AssetObjects, asset.id)
    chosen = masks.shown_groups(await account_settings.get_all(db, account.id))
    stack = await _stack_frames(db, account, asset)
    time_written = (
        await db.scalar(
            select(TimeWrite.id)
            .where(TimeWrite.asset_id == asset.id, TimeWrite.undone_at.is_(None))
            .order_by(TimeWrite.created_at.desc())
            .limit(1)
        )
        if asset.written_shift_s is not None or is_fixed(asset)
        else None
    )
    return AssetDetail(
        id=asset.id,
        type=asset.type,
        file_name=asset.original_file_name,
        local_taken_at=asset.local_taken_at,
        taken_at=asset.taken_at,
        time_zone=asset.time_zone,
        immich_local_at=_moved(asset),
        written_shift_s=asset.written_shift_s,
        time_write_id=time_written,
        camera_make=asset.camera_make,
        camera_model=asset.camera_model,
        lens_model=asset.lens_model,
        width=asset.width,
        height=asset.height,
        spherical=is_spherical(asset),
        live=asset.live_video_id is not None,
        latitude=asset.latitude,
        longitude=asset.longitude,
        city=asset.city,
        state=asset.state,
        country=asset.country,
        review_status=asset.review_status,
        date_mark=date_mark_of(asset),
        date_fixed_from=asset.date_fixed_from if is_fixed(asset) else None,
        date_fixed_writable=time_write.fixed_writable(asset),
        place_mark=place_mark_of(asset),
        albums=[
            AlbumRef(id=a.id, name=a.name, can_change_photos=a.role in WRITE_ROLES) for a in albums
        ],
        location_history=[LocationChangeItem.of(change) for change in history],
        can_undo=last_applied is not None,
        previous_id=previous_id,
        next_id=next_id,
        immich_url=(
            f"{settings.immich_browser_url}/photos/{asset.immich_id}"
            if settings.immich_browser_url
            else None
        ),
        version=asset.thumbhash,
        locked=asset.visibility == "locked",
        archived=asset.visibility == "archive",
        objects=found.groups if found else None,
        little_background=found is not None
        and masks.cover(found.groups, chosen) >= masks.LITTLE_BACKGROUND,
        direction=(
            DirectionOut(
                heading=direction.heading,
                accuracy=direction.accuracy,
                source=direction.source,
                source_ref=direction.source_ref,
            )
            if direction
            else None
        ),
        stack=stack,
    )


async def _stack_frames(db: DbDep, account: Account, asset: Asset) -> list[StackFrame]:
    """The photos of the asset's stack the account sees (the archive and the open locked folder
    too), the one Immich shows first, then in the gallery order."""
    if asset.stack_id is None:
        return []
    every = GalleryFilter(archive="with", locked_folder="with")
    frames = await db.scalars(
        select(Asset)
        .where(*every.conditions(account), Asset.stack_id == asset.stack_id)
        .order_by(Asset.stack_primary.desc(), *gallery_order())
    )
    return [
        StackFrame(
            id=frame.id,
            file_name=frame.original_file_name,
            version=frame.thumbhash,
            has_location=frame.latitude is not None,
            primary=frame.stack_primary,
        )
        for frame in frames
    ]


@router.get("/{asset_id}")
async def get_asset(
    asset_id: UUID, account: CurrentAccount, db: DbDep, filters: FilterDep, settings: SettingsDep
) -> AssetDetail:
    asset = await _readable_asset(db, account, asset_id)
    if asset.account_id != account.id:
        return await _partner_detail(db, asset, settings)
    return await _detail(db, account, asset, filters, settings)


def _moved(asset: Asset) -> datetime | None:
    # A date set right (D-335) is not where Immich has it: told apart, as a date set.
    if is_fixed(asset):
        return None
    return asset.immich_local_at if asset.immich_local_at != asset.local_taken_at else None


async def _partner_detail(db: DbDep, asset: Asset, settings: Settings) -> AssetDetail:
    """A partner's photo as its card shows it (D-269): what the photo is, not what its owner did
    with it."""
    names = await partners.names(db, {asset.account_id})
    return AssetDetail(
        id=asset.id,
        type=asset.type,
        file_name=asset.original_file_name,
        local_taken_at=asset.local_taken_at,
        taken_at=asset.taken_at,
        time_zone=asset.time_zone,
        immich_local_at=_moved(asset),
        camera_make=asset.camera_make,
        camera_model=asset.camera_model,
        lens_model=asset.lens_model,
        width=asset.width,
        height=asset.height,
        spherical=is_spherical(asset),
        live=asset.live_video_id is not None,
        latitude=asset.latitude,
        longitude=asset.longitude,
        city=asset.city,
        state=asset.state,
        country=asset.country,
        # How far the partner got with it is theirs; the word on its date is of the photo.
        review_status="new",
        date_mark=date_mark_of(asset),
        date_fixed_from=asset.date_fixed_from if is_fixed(asset) else None,
        place_mark=place_mark_of(asset),
        albums=[],
        location_history=[],
        can_undo=False,
        previous_id=None,
        next_id=None,
        immich_url=(
            f"{settings.immich_browser_url}/photos/{asset.immich_id}"
            if settings.immich_browser_url
            else None
        ),
        version=asset.thumbhash,
        partner=names.get(asset.account_id, ""),
    )


@router.put("/{asset_id}/review")
async def set_review(
    asset_id: UUID,
    body: ReviewUpdate,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
) -> AssetDetail:
    """Marks the photo as skipped / not applicable, or returns it to the to-do list."""
    asset = await _own_asset(db, account, asset_id)
    asset.review_status = body.status
    await db.commit()
    return await _detail(db, account, asset, filters, settings)


class PlaceMarkUpdate(BaseModel):
    # None: the location is exact.
    mark: PlaceMark | None


@router.put("/{asset_id}/place-mark")
async def set_place_mark(
    asset_id: UUID,
    body: PlaceMarkUpdate,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
) -> AssetDetail:
    """Says how exact the location of the photo is (D-321): a rough one is no reference for
    the place of another."""
    asset = await _own_asset(db, account, asset_id)
    if asset.latitude is None:
        raise ApiError(409, "place_mark_no_location")
    asset.place_mark = body.mark
    await embeddings.refresh_located(db, asset_id=asset.id)
    await db.commit()
    return await _detail(db, account, asset, filters, settings)


class DateMarkUpdate(BaseModel):
    # None: the date is as recorded.
    mark: DateMark | None
    # The date set right (D-335), as exact as `mark` says; None: the date as Immich has it.
    fixed_at: datetime | None = None


@router.put("/{asset_id}/date-mark")
async def set_date_mark(
    asset_id: UUID,
    body: DateMarkUpdate,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
) -> AssetDetail:
    """Marks the date of the photo wrong or rough (D-320), or as recorded again: a photo with a
    mark is no neighbor in time of another."""
    asset = await _own_asset(db, account, asset_id)
    set_mark(asset, body.mark, body.fixed_at)
    await db.commit()
    return await _detail(db, account, asset, filters, settings)


class DateWriteOut(BaseModel):
    batch_id: UUID


@router.post("/{asset_id}/date-fixed/write", dependencies=[Depends(get_secret_box)])
async def write_fixed_date(asset_id: UUID, account: CurrentAccount, db: DbDep) -> DateWriteOut:
    """Queues writing the date set right of the photo in Immich (D-335), by a button of its
    card; undone as a time written (`/api/time-writes/undo`)."""
    asset = await _own_asset(db, account, asset_id)
    if not time_write.fixed_writable(asset):
        raise ApiError(409, "date_fixed_not_writable")
    return DateWriteOut(batch_id=await time_write.queue_write_fixed(db, account.id, asset.id))


@router.get("/{asset_id}/suggestions")
async def suggestions(
    asset_id: UUID,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    exclude_camera: Annotated[list[str] | None, Query()] = None,
    same_camera_only: bool = False,
    pending: Annotated[list[str] | None, Query(max_length=MAX_PENDING)] = None,
    without_partners: bool = False,
) -> list[ModuleSuggestions]:
    """Candidates of the core modules (computed now) and the latest results of worker modules.

    `pending` ("<asset id>,<lat>,<lon>"): locations saved in the browser a moment ago and not
    sent yet; the time neighbors take them as they are. `without_partners`: the photos of
    partners are left out for this photo (D-269).
    """
    asset = await _own_asset(db, account, asset_id)
    cameras = frozenset(exclude_camera or ())
    return await _suggestions(
        db,
        account,
        asset,
        settings,
        cameras,
        same_camera_only,
        _pending(pending or []),
        with_partners=not without_partners,
    )


def _pending(values: list[str]) -> dict[UUID, tuple[float, float]]:
    found: dict[UUID, tuple[float, float]] = {}
    for value in values:
        try:
            asset_id, latitude, longitude = value.split(",")
            point = LocationUpdate(latitude=float(latitude), longitude=float(longitude))
            found[UUID(asset_id)] = (point.latitude, point.longitude)
        except ValueError as exc:
            raise ApiError(422, "pending_invalid") from exc
    return found


@router.post("/{asset_id}/modules/{module_id}/run")
async def run_module(
    asset_id: UUID,
    module_id: str,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    exclude_camera: Annotated[list[str] | None, Query()] = None,
    same_camera_only: bool = False,
    body: RunRequest | None = None,
    without_partners: bool = False,
) -> list[ModuleSuggestions]:
    """Queues a worker module for the photo, or a part of it, ahead of the background runs
    (FR-34, FR-35)."""
    cameras = frozenset(exclude_camera or ())
    partnered = not without_partners
    if module_id == details.MODULE_ID:
        # Compares the photo with its most similar photos; nothing to queue when there are
        # none, or all were compared already.
        asset = await _own_asset(db, account, asset_id)
        personal = await account_settings.get_all(db, account.id)
        await details.enqueue(
            db,
            asset,
            settings,
            personal["details_candidates_manual"],
            worker_queue.PRIORITY_USER,
        )
        return await _suggestions(
            db, account, asset, settings, cameras, same_camera_only, with_partners=partnered
        )
    if module_id not in REMOTE_MODULES or module_id == worker_queue.STREET_MODULE:
        # Street-level images are compared from their strip, which names them.
        raise ApiError(404, "module_not_found")
    asset = await _own_asset(db, account, asset_id)
    region = body.region.model_dump() if body and body.region else None
    turn = body.turn if body else 0
    await worker_queue.enqueue_module(
        db, asset, module_id, worker_queue.PRIORITY_USER, region, turn
    )
    return await _suggestions(
        db, account, asset, settings, cameras, same_camera_only, with_partners=partnered
    )


async def _suggestions(
    db: DbDep,
    account: Account,
    asset: Asset,
    settings: SettingsDep,
    exclude_cameras: frozenset[str],
    same_camera_only: bool = False,
    pending: dict[UUID, tuple[float, float]] | None = None,
    *,
    with_partners: bool = True,
) -> list[ModuleSuggestions]:
    ctx = ModuleContext(
        db=db,
        account=account,
        asset=asset,
        settings=settings,
        exclude_cameras=exclude_cameras,
        same_camera_only=same_camera_only,
        pending=pending or {},
        with_partners=with_partners,
    )
    result = []
    for module in MODULES:
        found = await module.run(ctx)
        if not found.shown:
            continue
        result.append(
            ModuleSuggestions(
                module=module.id,
                version=module.version,
                color=module.color,
                shape=module.shape,
                candidates=[
                    CandidateItem(rank=rank, **vars(candidate))
                    for rank, candidate in enumerate(found.candidates, start=1)
                ],
                track=[TrackPointItem(**vars(point)) for point in found.track],
                cameras=[CameraCountItem(**vars(camera)) for camera in found.cameras],
                note=found.note,
                shift_s=found.shift_s,
                key=module.id,
            )
        )

    runs = await worker_queue.latest_runs(db, asset.id)
    region_runs = await worker_queue.latest_runs(db, asset.id, region=True)
    workers = await worker_queue.active_workers(
        db, timedelta(minutes=settings.worker_active_minutes)
    )
    available = {module for worker in workers for module in worker.enabled_modules}
    loading = {w.state_module for w in workers if w.state in worker_queue.MODEL_STATES}
    paused = await worker_queue.paused_modules(db)
    for remote in SUGGESTING_MODULES.values():
        whole = await _remote(
            db, asset, remote, runs.get(remote.id), available, settings, with_partners
        )
        whole.paused = worker_queue.is_paused(paused, remote.id)
        whole.worker_loading = remote.id in loading
        if remote.id == similar.MODULE_ID:
            compared = runs.get(details.MODULE_ID)
            waiting = await db.get(Job, compared.job_id) if compared and compared.job_id else None
            whole.details = DetailsState(
                status=compared.status if compared else "not_run",
                worker_available=details.MODULE_ID in available,
                queue_position=await worker_queue.queue_position(db, compared)
                if compared
                else None,
                urgent=waiting is not None and waiting.priority >= worker_queue.PRIORITY_USER,
            )
        result.append(whole)
        # The run on a part of the photo, if any, right after the one on the whole photo.
        if run := region_runs.get(remote.id):
            result.append(await _remote(db, asset, remote, run, available, settings, with_partners))

    # In the order of the account (the sort is stable: a part stays after its whole photo).
    displays = await module_display.get(db, account.id)
    order = {d.module: i for i, d in enumerate(displays)}
    hidden = {d.module for d in displays if d.hidden}
    for block in result:
        block.hidden = block.module in hidden
    await locked.mask_sources(db, account, result)
    # Similar photos with a suggestion confirmed by details go before every other module
    # (a personal setting, D-228): nothing else is right as often.
    personal = await account_settings.get_all(db, account.id)
    lifted = personal["details_first"] and any(
        candidate.evidence.get("confirmed")
        for block in result
        if block.module == similar.MODULE_ID and block.region is None
        for candidate in block.candidates
    )

    def place(block: ModuleSuggestions) -> tuple[bool, int]:
        first = lifted and block.module == similar.MODULE_ID
        return (not first, order.get(block.module, len(order)))

    return sorted(result, key=place)


async def _remote(
    db: DbDep,
    asset: Asset,
    remote: RemoteModule,
    run: ModuleRun | None,
    available: set[str],
    settings: Settings,
    with_partners: bool = True,
) -> ModuleSuggestions:
    region = RegionIn(**run.region) if run and run.region else None
    minimum, weak_below, confident_from = _thresholds(remote.id, settings)
    found: list[dict[str, Any]] = []
    note = None
    if run and run.status == "done":
        if remote.id == similar.MODULE_ID:
            # A photo of a pet or a document: its view tells no place, whatever looks like it
            # (D-200). The suggestions stay, folded. Not for a part, chosen to look past that.
            if region is None and (await view_groups.of_photo(db, asset.account_id, asset.id))[1]:
                note = "no_sign_of_place"
                # All of them weak.
                weak_below = confident_from = float("inf")
            # Searched now, so that it sees the library as it is (D-105).
            found = [
                vars(candidate)
                for candidate in await similar.suggest(
                    db, run, asset.account_id, asset.local_taken_at, settings, with_partners
                )
            ]
        else:
            found = run.candidates
    return ModuleSuggestions(
        module=remote.id,
        version=(run.module_version if run else None) or "",
        color=remote.color,
        shape=remote.shape,
        candidates=[
            CandidateItem(
                rank=rank, tier=_tier(candidate["score"], weak_below, confident_from), **candidate
            )
            for rank, candidate in enumerate([c for c in found if c["score"] >= minimum], start=1)
        ],
        track=[],
        cameras=[],
        note=note,
        status=run.status if run else "not_run",
        runnable=True,
        worker_available=remote.id in available,
        error=run.error if run else None,
        error_code=run.error_code if run else None,
        finished_at=run.finished_at if run else None,
        queue_position=await worker_queue.queue_position(db, run) if run else None,
        key=f"{remote.id}:region" if region else remote.id,
        region=region,
        turn=run.turn if run else 0,
    )


@asynccontextmanager
async def _immich(
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
    account: Account,
    db: AsyncSession | None = None,
    assets: Sequence[Asset] = (),
) -> AsyncIterator[ImmichClient]:
    """An Immich client for the account, to change `assets` with (the session of the locked
    folder when one of them is locked); Immich failures become API errors."""
    assert settings.immich_url is not None  # guaranteed by SecretBoxDep
    if db is not None and assets:
        client = await locked.client_for(db, box, factory, settings, account, assets)
    else:
        client = factory(settings.immich_url, box.decrypt(account.api_key_encrypted))
    try:
        async with client:
            yield client
    except ImmichError as exc:
        raise _api_error(exc) from exc


def _api_error(exc: ImmichError) -> ApiError:
    if isinstance(exc, ImmichUnreachableError):
        return ApiError(502, "immich_unreachable")
    if isinstance(exc, ImmichAuthError):
        return ApiError(502, "immich_invalid_api_key")
    if isinstance(exc, ImmichPermissionError):
        return ApiError(403, "immich_missing_permissions", permissions=[])
    return ApiError(502, "immich_error")


class RotateRequest(BaseModel):
    # Clockwise, on top of how the photo is shown now.
    turn: Literal[90, 180, 270]


@router.post("/{asset_id}/rotate")
async def rotate(
    asset_id: UUID,
    body: RotateRequest,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> AssetDetail:
    """Saves the photo rotated in Immich (as an edit; the original file is not changed)."""
    asset = await _own_asset(db, account, asset_id)
    if await rotation.is_turning(db, asset):
        # A turn of the selection is on its way: this one would add to it.
        raise ApiError(409, "rotate_in_progress")
    try:
        async with _immich(settings, factory, box, account, db, [asset]) as client:
            await rotation.save_turn(db, client, asset, body.turn)
    except ApiError as exc:
        if exc.code == "immich_missing_permissions":
            raise ApiError(403, exc.code, permissions=list(EDIT_PERMISSIONS)) from exc
        raise
    return await _detail(db, account, asset, filters, settings)


@router.put("/{asset_id}/location")
async def set_location(
    asset_id: UUID,
    body: LocationUpdate,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> AssetDetail:
    """Writes the location the user picked to Immich (FR-50)."""
    asset = await _own_asset(db, account, asset_id)
    # Set on the way of the Day: with the shift of the clock it was set by (D-337).
    shift_s = (
        (await clocks.load(db, account.id))
        .shift(
            asset.account_id,
            camera_value(asset.camera_make, asset.camera_model),
            asset.local_taken_at,
            asset.clock_zone,
        )
        .shift_s
        if body.via is not None
        else None
    )
    async with _immich(settings, factory, box, account, db, [asset]) as client:
        await locations.write_location(
            db,
            client,
            asset,
            body.latitude,
            body.longitude,
            source=body.via or "manual",
            tag=settings.estimated_tag,
            place_mark=body.place_mark,
            clock_shift_s=shift_s,
        )
    if body.direction is not None:
        d = body.direction
        await directions.keep(db, asset.id, d.heading, d.accuracy, d.source, d.source_ref)
        await db.commit()
    await details.after_location(db, [asset])
    await time_fix.queue(db, [asset])
    return await _detail(db, account, asset, filters, settings)


@router.put("/{asset_id}/direction")
async def set_direction(
    asset_id: UUID,
    body: DirectionIn,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
) -> AssetDetail:
    """Keeps which way the camera looked (in the app only: Immich has no field for it)."""
    asset = await _own_asset(db, account, asset_id)
    await directions.keep(db, asset.id, body.heading, body.accuracy, body.source, body.source_ref)
    await db.commit()
    return await _detail(db, account, asset, filters, settings)


@router.delete("/{asset_id}/direction")
async def forget_direction(
    asset_id: UUID,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
) -> AssetDetail:
    asset = await _own_asset(db, account, asset_id)
    await directions.forget(db, asset.id)
    await db.commit()
    return await _detail(db, account, asset, filters, settings)


@router.post("/{asset_id}/location/undo")
async def undo_location(
    asset_id: UUID,
    account: CurrentAccount,
    db: DbDep,
    filters: FilterDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> AssetDetail:
    """Restores the coordinates replaced by the last write (FR-51)."""
    asset = await _own_asset(db, account, asset_id)
    async with _immich(settings, factory, box, account, db, [asset]) as client:
        await locations.undo_last(db, client, asset, tag=settings.estimated_tag)
    await details.after_location(db, [asset])
    await time_fix.queue(db, [asset])
    return await _detail(db, account, asset, filters, settings)


@router.get("/{asset_id}/video")
async def video(
    asset_id: UUID,
    request: Request,
    account: CurrentAccount,
    db: DbDep,
    box: SecretBoxDep,
    range_: Annotated[str | None, Header(alias="range")] = None,
) -> StreamingResponse:
    """The video as Immich plays it, streamed; the browser seeks with byte ranges. For a Live
    Photo, its moving part (a hidden video of Immich, D-311)."""
    asset = await _readable_asset(db, account, asset_id)
    played = asset.immich_id if asset.type == "VIDEO" else asset.live_video_id
    if played is None:
        raise ApiError(422, "not_a_video")
    streamer: VideoStreamer | None = request.app.state.videos
    if streamer is None:
        raise ApiError(502, "immich_unreachable")
    # A partner's video plays with the account's own key, as its thumbnail (D-269).
    session = await locked.image_session(db, box, asset) if asset.account_id == account.id else None
    # Not held while the video plays (D-299).
    await db.commit()
    try:
        stream = await streamer.open(
            box.decrypt(account.api_key_encrypted), played, range_, session_token=session
        )
    except ImmichError as exc:
        raise _api_error(exc) from exc
    return StreamingResponse(
        stream.chunks,
        status_code=stream.status_code,
        headers=stream.headers
        | {"Cache-Control": LOCKED_CACHE_CONTROL if session else "private, no-cache"},
        background=BackgroundTask(stream.aclose),
    )


@router.get("/{asset_id}/thumbnail")
async def thumbnail(
    asset_id: UUID,
    request: Request,
    account: CurrentAccount,
    db: DbDep,
    box: SecretBoxDep,
    factory: ImmichFactoryDep,
    settings: SettingsDep,
    size: ThumbnailSize = "thumbnail",
    turn: int = 0,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """The photo as Immich shows it, or turned clockwise as the user turned it in the app."""
    if turn not in TURNS:
        raise ApiError(422, "turn_invalid")
    asset = await _readable_asset(db, account, asset_id)
    # A partner's photo is asked for with the account's own key: Immich lets it see what the
    # partner shares (D-269); never one of the locked folder.
    session = await locked.image_session(db, box, asset) if asset.account_id == account.id else None
    etag = f'"{asset.immich_id}-{asset.immich_updated_at.timestamp():.0f}-{size}-{turn}"'
    headers = {"ETag": etag, "Cache-Control": IMAGE_CACHE_CONTROL}
    if session:
        # A locked photo is never kept by the browser.
        headers = {"Cache-Control": LOCKED_CACHE_CONTROL}
    elif if_none_match == etag:
        return Response(status_code=304, headers=headers)

    # The connection to the database goes back to the pool while Immich is waited for: a quick
    # scroll asks for dozens of thumbnails, and they held up the rest of the app (D-299).
    await db.commit()
    fetcher: ThumbnailFetcher = request.app.state.thumbnails
    try:
        image = await fetcher.fetch(
            box.decrypt(account.api_key_encrypted),
            asset.immich_id,
            size,
            asset.is_edited,
            session_token=session,
            gone=request.is_disconnected,
        )
    except Abandoned:
        return Response(status_code=CLIENT_GONE)
    except ImmichError as exc:
        if (
            exc.status == 400
            and asset.account_id == account.id
            and await locked.hide_if_gone(db, box, factory, settings, account, asset)
        ):
            raise ApiError(404, "asset_not_found") from exc
        raise _api_error(exc) from exc
    if not turn:
        return Response(content=image.content, media_type=image.media_type, headers=headers)
    try:
        content = await asyncio.to_thread(turned, image.content, turn)
    except UnreadableImage as exc:
        raise ApiError(422, "image_invalid") from exc
    return Response(content=content, media_type="image/jpeg", headers=headers)
