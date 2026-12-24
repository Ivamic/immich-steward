# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Day on the map: the photos of all the cameras of a day on one time (`steward.day`, D-319)."""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, Field

from steward import account_settings, clocks, tracks
from steward import day as days
from steward.api.assets import AssetItem
from steward.api.clocks import PeriodOut, owner_of, period_out
from steward.deps import CurrentAccount, DbDep, SettingsDep
from steward.errors import ApiError
from steward.gallery import (
    details_confirmed_ids,
    geoclip_confident_ids,
    nearby_levels,
    similar_confident_ids,
)

router = APIRouter(prefix="/day")


class DayPhotoOut(BaseModel):
    asset_id: UUID
    file_name: str
    type: str
    # Whose camera (the owner of the photo) and which.
    owner_id: UUID
    camera: str
    # What the clock of the camera showed, and the time it is laid on (with the shift).
    clock: datetime
    time: datetime
    shift_s: int
    period_id: UUID | None
    # A partner's camera: the shift its owner set, where the account set another one.
    owner_shift_s: int | None
    latitude: float | None
    longitude: float | None
    # camera | steward | None, and what put it there for "steward" (manual, or a module).
    place: str | None
    place_source: str | None
    # How precise the location is: country | region | city | district, None when exact.
    place_mark: str | None
    version: str | None
    # A partner's photo: whose (D-269).
    partner: str | None
    # The evening before or the morning after.
    overlap: bool
    # Other copies of the same file (the same time, or whole hours off), shown as this one.
    copies: list[UUID]
    # Its date was set right by the user (D-335): its time is no clock, no shift for it.
    fixed: bool
    # For its tile, as the gallery shows it (the hints of a photo without a location too).
    item: AssetItem


class SuggestionOut(BaseModel):
    asset_id: UUID
    latitude: float
    longitude: float
    radius_m: float
    before: UUID | None
    after: UUID | None
    gap_s: float
    # On the track of this device (D-329), not between the photos of the day.
    track_id: UUID | None = None


class TrackPointOut(BaseModel):
    # On the time of the day.
    time: datetime
    latitude: float
    longitude: float
    accuracy: float | None


class TrackFileShiftOut(BaseModel):
    id: UUID
    name: str
    shift_s: int


class DayTrackOut(BaseModel):
    device_id: UUID
    name: str
    # The cameras of the account that went with it that day: their photos are set on it.
    cameras: list[str]
    # Of the others, those whose photos with a location lie on it already.
    likely: list[str]
    # Every point, or every n-th of a long one (the ends of the runs always).
    points: list[TrackPointOut]
    # The spans it covers, on the time of the day.
    runs: list[tuple[datetime, datetime]]
    # The files its points of the day come from, with the shift of their time (D-334).
    files: list[TrackFileShiftOut]


class DayWayOut(BaseModel):
    """The way of a camera over the day, through its photos with a location of their own."""

    owner_id: UUID
    camera: str
    # The account's own cameras that went along it that day: their photos are set on it.
    cameras: list[str]
    # Of the others, those whose photos with a location lie on it already.
    likely: list[str]


class MemberOut(BaseModel):
    """A camera (of the account or of a partner) or a track device of the account (D-337)."""

    owner_id: UUID | None = None
    camera: str | None = None
    device_id: UUID | None = None


class TogetherOut(BaseModel):
    """A camera of the account whose photos with a location lie on the way or the track of
    another, the two not in one group yet."""

    camera: str
    other: MemberOut


class MovedOut(BaseModel):
    asset_id: UUID
    latitude: float
    longitude: float
    radius_m: float
    distance_m: float
    # On the track of this device now (D-329).
    track_id: UUID | None = None


class CarryOut(BaseModel):
    period: PeriodOut
    days: int
    # The camera took nothing for this many days before (or after): its clock may be off.
    idle_days: int | None


class DayCameraOut(BaseModel):
    owner_id: UUID
    camera: str
    label: str
    photos: int
    located: int
    periods: list[PeriodOut]
    carry: CarryOut | None
    # A partner's camera the account set another shift for than its owner did.
    differs: bool
    # Hidden: its photos are not in the day.
    hidden: bool
    # Its photos are laid by the moment they were taken (their zone is in their files): no
    # shift is needed to line it up.
    timed: bool = False
    # A partner's camera: whose (D-269); None for the account's own.
    partner: str | None = None


class CutOut(BaseModel):
    owner_id: UUID
    camera: str
    before: UUID
    after: UUID
    step_s: float


class DayOut(BaseModel):
    day: date
    # The day with the evening before and the morning after, on the time of the day.
    start: datetime
    end: datetime
    cameras: list[DayCameraOut]
    photos: list[DayPhotoOut]
    suggestions: list[SuggestionOut]
    # Set on the way, the way elsewhere now (the clocks changed): to set again (D-328).
    moved: list[MovedOut]
    # With a location, a track of their camera has them elsewhere: set on it only when asked to,
    # over the location of the camera too (D-356).
    over: list[MovedOut]
    cuts: list[CutOut]
    # Photos whose date is right only to the day (D-320): of the day, at no time of it; and how
    # many more of the day have their date marked wrong or rough, left out.
    rough: list[DayPhotoOut]
    undated: int
    # How far the time of the day is from UTC (the photos with a zone tell it); None: unknown.
    utc_offset_s: int | None
    previous: date | None
    next: date | None
    previous_unlocated: date | None
    next_unlocated: date | None
    # The first and the last day with photos.
    first: date | None
    last: date | None
    # The tracks of the account over the day (D-329), and the offset from UTC they are laid with
    # (`track_offset_rough`: told only by their longitude).
    tracks: list[DayTrackOut] = []
    # The ways of the cameras, and the account's cameras that went along each (D-336): a photo
    # without a location is set on the way of its own camera and of those only.
    ways: list[DayWayOut] = []
    # Those that were together that day (D-337), and the pairs that seem to have been.
    groups: list[list[MemberOut]] = []
    together: list[TogetherOut] = []
    track_offset_s: int | None = None
    track_offset_rough: bool = False


class TripOut(BaseModel):
    # By the clock of the camera: from the start of the first day to the end of the last.
    valid_from: datetime
    valid_to: datetime


class CalendarDayOut(BaseModel):
    day: date
    photos: int
    # Without a location, with a day to place them on.
    unlocated: int


class MonthOut(BaseModel):
    days: list[CalendarDayOut]


@router.get("/month/{month}")
async def get_month(
    month: Annotated[str, Path(pattern=r"^\d{4}-\d{2}$")],
    account: CurrentAccount,
    db: DbDep,
    without_partners: bool = False,
    hide: Annotated[list[str] | None, Query(max_length=100)] = None,
) -> MonthOut:
    """The days of a month ("2024-05") with photos, as the Day shows them (`hide`: the cameras
    left out, as for the day): the calendar of the Day."""
    try:
        first = date.fromisoformat(f"{month}-01")
    except ValueError as error:
        raise ApiError(422, "day_month_invalid") from error
    found = await days.month(db, account.id, first, not without_partners, _hidden(hide))
    return MonthOut(days=[CalendarDayOut(**d.__dict__) for d in found])


@router.get("/{day}/trip")
async def get_trip(
    day: date, camera: str, account: CurrentAccount, db: DbDep, owner_id: UUID | None = None
) -> TripOut:
    """The journey of the camera around the day: the days it took photos on one after another
    (with at most two days without one between them)."""
    valid_from, valid_to = await days.trip(
        db, await owner_of(db, account.id, owner_id), camera, day
    )
    return TripOut(valid_from=valid_from, valid_to=valid_to)


class LatestOut(BaseModel):
    # The latest day with a photo without a location; None: every photo has one.
    day: date | None


@router.get("")
async def latest_day(account: CurrentAccount, db: DbDep) -> LatestOut:
    """Where the Day opens from the menu."""
    return LatestOut(day=await days.latest_unlocated(db, account.id))


@router.get("/{day}")
async def get_day(
    day: date,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    without_partners: bool = False,
    trying: Annotated[list[str] | None, Query(max_length=20)] = None,
    hide: Annotated[list[str] | None, Query(max_length=100)] = None,
    trying_from: datetime | None = None,
) -> DayOut:
    """The day; `trying`: shifts being tried, each "owner id|seconds|camera" (not set), from
    `trying_from` of the clock of the camera on when given (a shift from a photo on);
    `hide`: cameras left out, each "owner id|camera"."""
    tried: dict[tuple[UUID, str], int] = {}
    for value in trying or []:
        try:
            owner, shift, camera = value.split("|", 2)
            owner_id, shift_s = UUID(owner), int(shift)
        except ValueError as error:
            raise ApiError(422, "clock_trying_invalid") from error
        if abs(shift_s) > clocks.MAX_SHIFT_S:
            raise ApiError(422, "clock_trying_invalid")
        tried[(await owner_of(db, account.id, owner_id), camera)] = shift_s
    since = trying_from.replace(tzinfo=None) if trying_from is not None else None
    found = await days.load(
        db, account.id, day, not without_partners, tried, _hidden(hide), trying_from=since
    )
    items = await _items(db, account.id, settings, found)

    def photo_out(p: days.DayPhoto) -> DayPhotoOut:
        return _photo_out(p, account.id, found, items)

    return DayOut(
        day=found.day,
        start=found.start,
        end=found.end,
        cameras=[
            DayCameraOut(
                owner_id=c.owner_id,
                camera=c.camera,
                label=c.label,
                photos=c.photos,
                located=c.located,
                periods=[period_out(p, account.id) for p in c.periods],
                carry=CarryOut(
                    period=period_out(c.carry.period, account.id),
                    days=c.carry.days,
                    idle_days=c.carry.idle_days,
                )
                if c.carry
                else None,
                differs=c.differs,
                hidden=c.hidden,
                timed=c.timed,
                partner=found.partner_names.get(c.owner_id) if c.owner_id != account.id else None,
            )
            for c in found.cameras
        ],
        photos=[photo_out(p) for p in found.photos],
        rough=[photo_out(p) for p in found.rough],
        undated=found.undated,
        suggestions=[SuggestionOut(**s.__dict__) for s in found.suggestions],
        moved=[MovedOut(**m.__dict__) for m in found.moved],
        over=[MovedOut(**m.__dict__) for m in found.over],
        cuts=[CutOut(**c.__dict__) for c in found.cuts],
        utc_offset_s=found.utc_offset_s,
        previous=found.previous,
        next=found.next,
        previous_unlocated=found.previous_unlocated,
        next_unlocated=found.next_unlocated,
        first=found.first,
        last=found.last,
        tracks=[_track_out(t, found.track_offset_s or 0) for t in found.tracks],
        ways=[DayWayOut(**w.__dict__) for w in found.ways],
        groups=[[MemberOut(**m.__dict__) for m in g] for g in found.groups],
        together=[
            TogetherOut(camera=t.camera, other=MemberOut(**t.other.__dict__))
            for t in found.together
        ],
        track_offset_s=found.track_offset_s,
        track_offset_rough=found.track_offset_rough,
    )


def _local(at: datetime, offset_s: int) -> datetime:
    """A moment (UTC) on the time of the day, without a zone, as the photos are."""
    return at.replace(tzinfo=None) + timedelta(seconds=offset_s) - (at.utcoffset() or timedelta())


def _track_out(found: days.DayTrack, offset_s: int) -> DayTrackOut:
    way = found.way
    return DayTrackOut(
        device_id=way.device_id,
        name=way.name,
        cameras=found.cameras,
        likely=found.likely,
        points=[
            TrackPointOut(
                time=_local(p.at, offset_s),
                latitude=p.latitude,
                longitude=p.longitude,
                accuracy=p.accuracy,
            )
            for p in way.drawn()
        ],
        runs=[(_local(a, offset_s), _local(b, offset_s)) for a, b in way.runs()],
        files=[TrackFileShiftOut(**f.__dict__) for f in way.files],
    )


class FitOut(BaseModel):
    device_id: UUID
    device_name: str
    # The shift of the clock found, and the photos with a location it laid on the track.
    shift_s: int
    anchors: int
    median_m: float
    # The best of the shifts an hour or more off: how clear the one found is.
    next_m: float | None
    # Each of those photos: how far from its place the track would be.
    distances: dict[UUID, float]


class FitsOut(BaseModel):
    # None: no track of the day takes two of its photos with a location.
    fit: FitOut | None


class AlongIn(BaseModel):
    # The way: whose camera (the account, or a partner), and which.
    owner_id: UUID
    way_camera: str = Field(max_length=512)
    # The account's own camera that went along it, or not.
    camera: str = Field(max_length=512)
    on: bool


@router.put("/{day}/ways", status_code=204)
async def go_along(day: date, body: AlongIn, account: CurrentAccount, db: DbDep) -> None:
    """A camera of the account went along the way of another camera that day, or not (D-336)."""
    owner_id = await owner_of(db, account.id, body.owner_id)
    if owner_id == account.id and body.way_camera == body.camera:
        raise ApiError(422, "day_way_own")
    await days.go_along(db, account.id, day, (owner_id, body.way_camera), body.camera, body.on)


class MemberIn(BaseModel):
    # A camera: whose (the account, or a partner), and which; or a track device of the account.
    owner_id: UUID | None = None
    camera: str | None = Field(default=None, max_length=512)
    device_id: UUID | None = None


class GroupIn(BaseModel):
    # join: they were together, one group of them and of the groups they are in;
    # leave: each goes on its own.
    action: Literal["join", "leave"]
    members: list[MemberIn] = Field(min_length=1, max_length=200)


@router.put("/{day}/groups", status_code=204)
async def set_group(day: date, body: GroupIn, account: CurrentAccount, db: DbDep) -> None:
    """Who was together on the day (D-337)."""
    members: list[days.Member] = []
    for m in body.members:
        if (m.device_id is None) == (m.camera is None):
            raise ApiError(422, "invalid_request")
        if m.device_id is not None:
            await tracks._device(db, account.id, m.device_id)
            members.append(days.Member.of_track(m.device_id))
        else:
            assert m.camera is not None
            owner_id = await owner_of(db, account.id, m.owner_id)
            members.append(days.Member.of_camera(owner_id, m.camera))
    if body.action == "join":
        await days.join(db, account.id, day, members)
    else:
        await days.leave(db, account.id, day, members)


@router.get("/{day}/fit")
async def get_fit(
    day: date,
    camera: str,
    account: CurrentAccount,
    db: DbDep,
    owner_id: UUID | None = None,
    without_partners: bool = False,
) -> FitsOut:
    """The shift of the clock of the camera that lays its photos with a location of the day on a
    track (D-329): offered, nothing is set."""
    owner = await owner_of(db, account.id, owner_id)
    found = await days.load(db, account.id, day, not without_partners)
    best = days.fit_camera(found, account.id, owner, camera)
    if best is None:
        return FitsOut(fit=None)
    return FitsOut(
        fit=FitOut(
            device_id=best.device_id,
            device_name=best.device_name,
            shift_s=best.fit.shift_s,
            anchors=best.fit.anchors,
            median_m=round(best.fit.median_m, 1),
            next_m=round(best.fit.next_m, 1) if best.fit.next_m is not None else None,
            distances={k: round(v, 1) for k, v in best.fit.distances.items()},
        )
    )


def _photo_out(
    p: days.DayPhoto, account_id: UUID, found: days.Day, items: dict[UUID, AssetItem]
) -> DayPhotoOut:
    return DayPhotoOut(
        asset_id=p.asset_id,
        file_name=p.file_name,
        type=p.type,
        owner_id=p.account_id,
        camera=p.camera,
        clock=p.clock,
        time=p.time,
        shift_s=p.shift_s,
        period_id=p.period_id,
        owner_shift_s=p.owner_shift_s,
        latitude=p.latitude,
        longitude=p.longitude,
        place=p.place,
        place_source=p.place_source,
        place_mark=p.place_mark,
        version=p.version,
        partner=found.partner_names.get(p.account_id) if p.account_id != account_id else None,
        overlap=p.overlap,
        copies=p.copies,
        fixed=p.fixed,
        item=items[p.asset_id],
    )


async def _items(
    db: DbDep, account_id: UUID, settings: SettingsDep, found: days.Day
) -> dict[UUID, AssetItem]:
    """The tiles of the photos, with the hints the gallery shows on those without a location."""
    assets = [p.asset for p in found.photos + found.rough if p.asset is not None]
    ids = [a.id for a in assets if a.latitude is None]
    confident = await geoclip_confident_ids(db, ids, settings.geoclip_confident_from)
    nearby = await nearby_levels(db, ids, settings.time_neighbors_nearby_minutes)
    similar = await similar_confident_ids(db, ids, settings.similar_confident_from)
    personal = await account_settings.get_all(db, account_id)
    confirmed = await details_confirmed_ids(db, ids, personal)
    return {
        a.id: AssetItem.of(
            a, a.id in confident, nearby.get(a.id), a.id in similar, a.id in confirmed
        )
        for a in assets
    }


def _hidden(hide: list[str] | None) -> set[tuple[UUID, str]]:
    """The cameras left out of the day, each "owner id|camera"."""
    hidden: set[tuple[UUID, str]] = set()
    for value in hide or []:
        owner, _, camera = value.partition("|")
        try:
            hidden.add((UUID(owner), camera))
        except ValueError as error:
            raise ApiError(422, "day_hide_invalid") from error
    return hidden
