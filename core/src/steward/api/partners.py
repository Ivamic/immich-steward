# SPDX-License-Identifier: AGPL-3.0-or-later
"""Partners (D-269): who shares their photos with the user through Immich, and whether their
photos with a location are suggestions for the user's own."""

from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel

from steward import partners
from steward.api.assets import _immich
from steward.deps import CurrentAccount, DbDep, ImmichFactoryDep, SecretBoxDep, SettingsDep
from steward.errors import ApiError
from steward.immich.compat import PARTNER_PERMISSION

router = APIRouter(prefix="/partners")


class PartnerOut(BaseModel):
    immich_user_id: UUID
    name: str
    # Their account in the app; None: they never signed in, nothing of theirs is known here.
    account_id: UUID | None
    used: bool


class PartnerList(BaseModel):
    # False: the API key lacks the permission, none is used.
    allowed: bool
    permission: str = PARTNER_PERMISSION
    partners: list[PartnerOut]


class PartnerUse(BaseModel):
    used: bool


@router.get("")
async def list_partners(
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> PartnerList:
    """Asks Immich now: a partner who stopped sharing is gone from the list and the search."""
    async with _immich(settings, factory, box, account) as client:
        found = await partners.refresh(db, client, account)
    return PartnerList(
        allowed=found.allowed,
        partners=[PartnerOut(**vars(p)) for p in found.partners],
    )


@router.put("/{partner_id}", status_code=204)
async def use_partner(
    partner_id: UUID, body: PartnerUse, account: CurrentAccount, db: DbDep
) -> Response:
    """Takes the partner's photos as suggestions, or leaves them out."""
    if not await partners.set_used(db, account.id, partner_id, body.used):
        raise ApiError(404, "partner_not_found")
    return Response(status_code=204)
