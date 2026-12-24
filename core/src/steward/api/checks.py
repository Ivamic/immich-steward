# SPDX-License-Identifier: AGPL-3.0-or-later
"""Places to check: where a camera seems to have jumped (`steward.place_checks`, D-361)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from steward import account_settings, details, locations, place_checks, time_fix
from steward.api.assets import AssetItem, _immich
from steward.api.selection import MAX_ASSETS, LocationWritten, _own_assets
from steward.deps import CurrentAccount, DbDep, ImmichFactoryDep, SecretBoxDep, SettingsDep
from steward.errors import ApiError
from steward.models import Asset
from steward.modules.time_neighbors import camera_label

router = APIRouter(prefix="/checks")

AssetIds = Annotated[list[UUID], Field(min_length=1, max_length=MAX_ASSETS)]


class SideOut(BaseModel):
    """One of the two places: where most of its photos are."""

    latitude: float
    longitude: float
    city: str | None
    state: str | None
    country: str | None
    photos: int


class CaseOut(BaseModel):
    # The first photo at the other place.
    id: UUID
    camera: str
    # By the clock of the camera, of the first photo and the last.
    first_at: datetime
    last_at: datetime
    # Between the first move and the last, in seconds.
    lasted_s: float
    switches: int
    distance_m: float
    # A move was too fast for a road; otherwise it may be a walk.
    fast: bool
    ok: bool
    # The first place and the other one.
    sides: list[SideOut]


class CasePhotoOut(BaseModel):
    side: int
    latitude: float
    longitude: float
    item: AssetItem


class CaseDetailOut(CaseOut):
    photos: list[CasePhotoOut]


class OkIn(BaseModel):
    ids: AssetIds
    ok: bool


class MoveIn(BaseModel):
    ids: AssetIds
    # The photos at the place they go to: each takes the point of the nearest in time.
    to: AssetIds


async def _cases(db: DbDep, account_id: UUID) -> list[place_checks.Case]:
    personal = await account_settings.get_all(db, account_id)
    return await place_checks.load(db, account_id, personal["check_repeats"])


async def _assets(db: DbDep, cases: list[place_checks.Case]) -> dict[UUID, Asset]:
    ids = {s.id for case in cases for s in case.shots}
    return {a.id: a for a in await db.scalars(select(Asset).where(Asset.id.in_(ids)))}


def _case(case: place_checks.Case, assets: dict[UUID, Asset]) -> CaseOut:
    sides = []
    for side in (0, 1):
        point = case.point(side)
        of = [s for s, at in zip(case.shots, case.sides, strict=True) if at == side]
        there = assets[next(s.id for s in of if (s.latitude, s.longitude) == point)]
        sides.append(
            SideOut(
                latitude=point[0],
                longitude=point[1],
                city=there.city,
                state=there.state,
                country=there.country,
                photos=len(of),
            )
        )
    ends = [s.at for s in case.shots if s.id in case.ends]
    return CaseOut(
        id=case.id,
        camera=camera_label(case.camera),
        first_at=assets[case.shots[0].id].local_taken_at,
        last_at=assets[case.shots[-1].id].local_taken_at,
        lasted_s=(ends[-1] - ends[0]).total_seconds(),
        switches=case.switches,
        distance_m=case.distance_m,
        fast=case.fast,
        ok=case.ok,
        sides=sides,
    )


@router.get("/places")
async def list_places(account: CurrentAccount, db: DbDep) -> list[CaseOut]:
    """The cases, those answered "all is right" too; the surest first."""
    cases = await _cases(db, account.id)
    assets = await _assets(db, cases)
    return [_case(c, assets) for c in cases]


@router.get("/places/{case_id}")
async def get_place(case_id: UUID, account: CurrentAccount, db: DbDep) -> CaseDetailOut:
    """A case with its photos; not found once it is set right."""
    case = next((c for c in await _cases(db, account.id) if c.id == case_id), None)
    if case is None:
        raise ApiError(404, "check_not_found")
    assets = await _assets(db, [case])
    return CaseDetailOut(
        **_case(case, assets).model_dump(),
        photos=[
            CasePhotoOut(
                side=side,
                latitude=s.latitude,
                longitude=s.longitude,
                item=AssetItem.of(assets[s.id]),
            )
            for s, side in zip(case.shots, case.sides, strict=True)
        ],
    )


@router.put("/places/ok", status_code=204)
async def set_ok(body: OkIn, account: CurrentAccount, db: DbDep) -> None:
    """The user's word that these photos are right where they are, or taken back."""
    await place_checks.set_ok(db, await _own_assets(db, account, body.ids), body.ok)


@router.post("/places/move")
async def move(
    body: MoveIn,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> LocationWritten:
    """Puts the photos at the place of the others, each at the point of the nearest of them in
    time; undone with `/selection/location/undo`."""
    if set(body.ids) & set(body.to):
        raise ApiError(422, "check_same_photos")
    assets = await _own_assets(db, account, body.ids)
    points = place_checks.places_for(assets, await _own_assets(db, account, body.to))
    if not points:
        raise ApiError(422, "check_no_place")
    async with _immich(settings, factory, box, account, db, assets) as client:
        written = await locations.write_each(db, client, assets, points, tag=settings.estimated_tag)
    await details.after_location(db, assets)
    await time_fix.queue(db, assets)
    return LocationWritten(batch_id=written.batch_id, written=written.written, skipped_located=0)
