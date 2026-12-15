# SPDX-License-Identifier: AGPL-3.0-or-later
"""The account's own photos near a point of the photo card, compared with the photo point by point
(`steward.nearby`, D-318)."""

from datetime import datetime, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from steward import account_settings, masks, nearby, partners, worker_queue
from steward.api.assets import _own_asset
from steward.config import Settings
from steward.deps import CurrentAccount, DbDep, SettingsDep
from steward.models import Account, Asset

router = APIRouter(prefix="/nearby")

Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class NearbyPhotoOut(BaseModel):
    asset_id: UUID
    file_name: str
    latitude: float
    longitude: float
    distance_m: float
    similarity: float | None
    local_taken_at: datetime
    version: str | None
    estimated: bool
    # A partner's photo: whose (D-269); None for the account's own.
    partner: str | None
    # In the locked folder (listed only while it is open).
    locked: bool = False
    # Points shared with the photo; None when the two were not compared. Whether people,
    # animals or vehicles were left out first, and whether that confirms the place.
    details: int | None
    masked: bool | None
    confirmed: bool
    # Compared with other masks than the account's now: compared again with the next batch.
    recheck: bool = False
    # Alike enough to go first; the others come after them (`nearby.ALIKE_FROM`).
    alike: bool = True
    lines: list[tuple[float, float, float, float]]


class NearbyOut(BaseModel):
    # The newest comparison of the photo point by point: none | queued | running | done | failed.
    status: str
    error_code: str | None = None
    # Active workers that run the module now: none, and the comparison waits.
    workers: int
    radius_m: float
    # The photos within the radius, and of them those not compared yet beyond the ones given.
    total: int = 0
    left: int = 0
    photos: list[NearbyPhotoOut] = Field(default_factory=list)


class CompareIn(BaseModel):
    latitude: Latitude
    longitude: Longitude
    without_partners: bool = False


def _limits(personal: dict[str, Any]) -> tuple[float, int, str, int]:
    """How far and how many at a time, as the account set them, and which comparisons are
    made again: those with other masks than now, from as many points as the background takes."""
    return (
        float(personal["nearby_radius_m"]),
        int(personal["nearby_batch"]),
        masks.key_of(personal),
        masks.recompute_from(personal),
    )


async def _out(
    db: AsyncSession,
    settings: Settings,
    account: Account,
    asset: Asset,
    latitude: float,
    longitude: float,
    with_partners: bool,
) -> NearbyOut:
    personal = await account_settings.get_all(db, account.id)
    radius_m, batch, mask_key, recheck_from = _limits(personal)
    near = await nearby.around(
        db, asset, latitude, longitude, with_partners, radius_m, batch, mask_key, recheck_from
    )
    found = near.photos
    names = await partners.names(db, {p.account_id for p in found if p.account_id != account.id})
    run = (await worker_queue.latest_runs(db, asset.id)).get(nearby.MODULE_ID)
    active = await worker_queue.active_workers(
        db, timedelta(minutes=settings.worker_active_minutes)
    )
    workers = sum(
        1
        for w in active
        if nearby.MODULE_ID in (w.modules or [])
        and nearby.MODULE_ID not in (w.disabled_modules or [])
    )
    return NearbyOut(
        status=run.status if run is not None else "none",
        error_code=run.error_code if run is not None else None,
        workers=workers,
        radius_m=radius_m,
        total=near.total,
        left=near.left,
        photos=[
            NearbyPhotoOut(
                asset_id=p.asset_id,
                file_name=p.file_name,
                latitude=p.latitude,
                longitude=p.longitude,
                distance_m=round(p.distance_m, 1),
                similarity=None if p.similarity is None else round(p.similarity, 3),
                local_taken_at=p.local_taken_at,
                version=p.version,
                estimated=p.estimated,
                partner=names.get(p.account_id) if p.account_id != account.id else None,
                locked=p.locked,
                details=p.shared.inliers if p.shared else None,
                masked=p.shared.masked if p.shared else None,
                confirmed=masks.is_confirmed(p.shared, personal),
                recheck=p.stale,
                alike=p.alike,
                lines=p.lines or [],
            )
            for p in found
        ],
    )


@router.get("/{asset_id}")
async def near_photos(
    asset_id: UUID,
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    without_partners: bool = False,
) -> NearbyOut:
    """The photos with a location near the point, nearest first: those compared with the photo
    already, with what the two share, then the next batch of the others; and the state of its
    comparison on a worker."""
    asset = await _own_asset(db, account, asset_id)
    return await _out(db, settings, account, asset, latitude, longitude, not without_partners)


@router.post("/{asset_id}/compare")
async def compare(
    asset_id: UUID, body: CompareIn, account: CurrentAccount, db: DbDep, settings: SettingsDep
) -> NearbyOut:
    """Compares the photo point by point with the next batch of the photos near the point it was
    not compared with yet, on a worker, ahead of the background; the photos stay in the home
    network."""
    asset = await _own_asset(db, account, asset_id)
    with_partners = not body.without_partners
    radius_m, batch, mask_key, recheck_from = _limits(
        await account_settings.get_all(db, account.id)
    )
    await nearby.compare(
        db,
        asset,
        body.latitude,
        body.longitude,
        with_partners,
        radius_m,
        batch,
        mask_key,
        recheck_from,
    )
    return await _out(db, settings, account, asset, body.latitude, body.longitude, with_partners)
