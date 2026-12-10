# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Day on the map: the photos of all the cameras of a day on one time (`steward.day`, D-319)."""

from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from steward import day as days
from steward.api.clocks import PeriodOut, period_out
from steward.deps import CurrentAccount, DbDep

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
    version: str | None
    # A partner's photo: whose (D-269).
    partner: str | None
    # The evening before or the morning after.
    overlap: bool
    # Other copies of the same file (the same time, or whole hours off), shown as this one.
    copies: list[UUID]


class SuggestionOut(BaseModel):
    asset_id: UUID
    latitude: float
    longitude: float
    radius_m: float
    before: UUID | None
    after: UUID | None
    gap_s: float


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
    cuts: list[CutOut]
    previous: date | None
    next: date | None
    previous_unlocated: date | None
    next_unlocated: date | None


@router.get("/{day}")
async def get_day(
    day: date, account: CurrentAccount, db: DbDep, without_partners: bool = False
) -> DayOut:
    found = await days.load(db, account.id, day, not without_partners)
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
            )
            for c in found.cameras
        ],
        photos=[
            DayPhotoOut(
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
                version=p.version,
                partner=found.partner_names.get(p.account_id)
                if p.account_id != account.id
                else None,
                overlap=p.overlap,
                copies=p.copies,
            )
            for p in found.photos
        ],
        suggestions=[SuggestionOut(**s.__dict__) for s in found.suggestions],
        cuts=[CutOut(**c.__dict__) for c in found.cuts],
        previous=found.previous,
        next=found.next,
        previous_unlocated=found.previous_unlocated,
        next_unlocated=found.next_unlocated,
    )
