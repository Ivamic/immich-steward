# SPDX-License-Identifier: AGPL-3.0-or-later
"""How far off the clocks of the cameras are, over periods (`steward.clocks`, D-319)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import clocks
from steward.clocks import Period
from steward.deps import CurrentAccount, DbDep
from steward.errors import ApiError
from steward.models import PartnerAccess

router = APIRouter(prefix="/clocks")

Source = Literal["manual", "carried", "pairs", "clock_photo"]


class PeriodOut(BaseModel):
    id: UUID
    # Whose camera (the owner of the photos), and whether the account set the period itself
    # (not: the owner of a partner's camera did).
    owner_id: UUID
    mine: bool
    camera: str
    valid_from: datetime | None
    valid_to: datetime | None
    # At the start; the clock goes off by the drift a day since (0 for most).
    shift_s: int
    drift_s_per_day: float
    relative_to: str | None
    source: str


def period_out(period: Period, account_id: UUID) -> PeriodOut:
    return PeriodOut(
        id=period.id,
        owner_id=period.owner_id,
        mine=period.account_id == account_id,
        camera=period.camera,
        valid_from=period.valid_from,
        valid_to=period.valid_to,
        shift_s=period.shift_s,
        drift_s_per_day=period.drift_s_per_day,
        relative_to=period.relative_to,
        source=period.source,
    )


class PeriodIn(BaseModel):
    camera: str = Field(max_length=512)
    # A partner's camera; the account's own when left out.
    owner_id: UUID | None = None
    # By the clock of the camera, without a zone; None: no end.
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    shift_s: int = Field(ge=-clocks.MAX_SHIFT_S, le=clocks.MAX_SHIFT_S)
    drift_s_per_day: float = Field(
        default=0.0, ge=-clocks.MAX_DRIFT_S_PER_DAY, le=clocks.MAX_DRIFT_S_PER_DAY
    )
    relative_to: str | None = Field(default=None, max_length=512)
    source: Source = "manual"


def _naive(value: datetime | None) -> datetime | None:
    """The clock of a camera has no zone: a time given with one is taken as it reads."""
    return value.replace(tzinfo=None) if value is not None else None


async def owner_of(db: AsyncSession, account_id: UUID, owner_id: UUID | None) -> UUID:
    """The owner of the camera: the account, or a partner whose photos it uses."""
    if owner_id is None or owner_id == account_id:
        return account_id
    found = await db.scalar(
        select(PartnerAccess.partner_id).where(
            PartnerAccess.account_id == account_id,
            PartnerAccess.partner_id == owner_id,
            PartnerAccess.used.is_(True),
        )
    )
    if found is None:
        raise ApiError(404, "clock_owner_not_found")
    return owner_id


@router.get("")
async def list_periods(
    account: CurrentAccount,
    db: DbDep,
    camera: str | None = None,
    owner_id: UUID | None = None,
) -> list[PeriodOut]:
    """The periods the account sees (of one camera), earliest first: those it set, and those
    its partners set for their cameras."""
    known = await clocks.load(db, account.id)
    keys = sorted(known.keys(), key=lambda k: (str(k[0]), k[1]))
    if camera is not None:
        owner = owner_id or account.id
        keys = [(owner, camera)]
    elif owner_id is not None:
        keys = [k for k in keys if k[0] == owner_id]
    return [
        period_out(p, account.id)
        for owner, of in keys
        for p in known.periods(owner, of) + known.owner_periods(owner, of)
    ]


@router.post("")
async def set_period(body: PeriodIn, account: CurrentAccount, db: DbDep) -> list[PeriodOut]:
    """Sets the shift of a camera over a period; the periods of the account it overlaps are cut.
    Answers the periods of the camera."""
    owner = await owner_of(db, account.id, body.owner_id)
    try:
        await clocks.set_period(
            db,
            account.id,
            body.camera,
            _naive(body.valid_from),
            _naive(body.valid_to),
            body.shift_s,
            body.source,
            body.relative_to,
            owner_id=owner,
            drift_s_per_day=body.drift_s_per_day,
        )
    except ValueError as error:
        raise ApiError(422, "clock_period_invalid", reason=str(error)) from error
    known = await clocks.load(db, account.id)
    return [
        period_out(p, account.id)
        for p in known.periods(owner, body.camera) + known.owner_periods(owner, body.camera)
    ]


@router.delete("", status_code=204)
async def reset_camera(
    camera: str, account: CurrentAccount, db: DbDep, owner_id: UUID | None = None
) -> Response:
    """Forgets the periods the account set for a camera: a partner's camera goes back to what
    its owner set."""
    await clocks.reset(db, account.id, await owner_of(db, account.id, owner_id), camera)
    return Response(status_code=204)


@router.delete("/{period_id}", status_code=204)
async def remove_period(period_id: UUID, account: CurrentAccount, db: DbDep) -> Response:
    if not await clocks.remove(db, account.id, period_id):
        raise ApiError(404, "clock_period_not_found")
    return Response(status_code=204)
