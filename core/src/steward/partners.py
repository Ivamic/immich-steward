# SPDX-License-Identifier: AGPL-3.0-or-later
"""Photos of partners as suggestions (0.16, D-269).

A user who shares their photos with the account through the partner sharing of Immich, and who
uses the app on this server too, has their photos with a location searched for the account's
own: by "nearby in time", "similar photos" and the details compared with them. Nothing is copied
or computed again: the search reads the partner's rows. Only what Immich lets the account see
(photos in the timeline, not in the trash, not in the locked folder), only while Immich says the
partner shares, and never changed: the app writes only to the account's own photos.

Who shares is asked of Immich with the account's key (`partner.read`, optional) at every sync
and when the user opens the list; a partner who stopped sharing is gone from then on.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from steward.immich import ImmichClient
from steward.immich.client import ImmichPermissionError
from steward.models import Account, Asset, PartnerAccess


@dataclass(frozen=True)
class Partner:
    """A user who shares their photos with the account, as the list of partners shows them."""

    immich_user_id: UUID
    name: str
    # Their account in the app; None: they never signed in to it, nothing of theirs is known.
    account_id: UUID | None
    used: bool


@dataclass(frozen=True)
class Partners:
    # False: the key of the account lacks partner.read; no partner is used.
    allowed: bool
    partners: list[Partner]


async def refresh(db: AsyncSession, client: ImmichClient, account: Account) -> Partners:
    """Asks Immich who shares their photos with the account and keeps those who use the app;
    the choice to leave one out stays. Without the permission none is kept."""
    try:
        shared = await client.partners_sharing_with_me()
    except ImmichPermissionError:
        await db.execute(delete(PartnerAccess).where(PartnerAccess.account_id == account.id))
        await db.commit()
        return Partners(allowed=False, partners=[])
    accounts = {
        row.immich_user_id: row
        for row in await db.scalars(
            select(Account).where(
                Account.immich_user_id.in_([p.id for p in shared]), Account.id != account.id
            )
        )
    }
    kept = {
        row.partner_id: row
        for row in await db.scalars(
            select(PartnerAccess).where(PartnerAccess.account_id == account.id)
        )
    }
    now = datetime.now(UTC)
    present = {a.id for a in accounts.values()}
    for partner_id, row in kept.items():
        if partner_id not in present:
            await db.delete(row)
    for partner_account in accounts.values():
        access = kept.get(partner_account.id)
        if access is None:
            access = PartnerAccess(account_id=account.id, partner_id=partner_account.id)
            db.add(access)
        access.checked_at = now
    await db.commit()
    used = {partner_id: row.used for partner_id, row in kept.items() if partner_id in present}
    partners = [
        Partner(
            immich_user_id=p.id,
            name=p.name or p.email,
            account_id=accounts[p.id].id if p.id in accounts else None,
            used=p.id in accounts and used.get(accounts[p.id].id, True),
        )
        for p in shared
    ]
    partners.sort(key=lambda p: (p.account_id is None, p.name.casefold()))
    return Partners(allowed=True, partners=partners)


async def set_used(db: AsyncSession, account_id: UUID, partner_id: UUID, used: bool) -> bool:
    """Whether the partner's photos are suggestions for the account; False: not a partner."""
    row = await db.get(PartnerAccess, (account_id, partner_id))
    if row is None:
        return False
    row.used = used
    await db.commit()
    return True


def sharing_with(account_id: UUID) -> Any:
    """The accounts whose photos the account uses as suggestions: a subquery."""
    return select(PartnerAccess.partner_id).where(
        PartnerAccess.account_id == account_id, PartnerAccess.used.is_(True)
    )


def readable(account_id: UUID, with_partners: bool = True) -> ColumnElement[bool]:
    """Photos the account may take suggestions from: its own, and those of its partners that
    Immich shows it (the timeline: not archived, not locked, not in the trash). Without
    `with_partners` (left out for one photo, D-269): its own only."""
    if not with_partners:
        return Asset.account_id == account_id
    return or_(
        Asset.account_id == account_id,
        and_(
            Asset.account_id.in_(sharing_with(account_id)),
            Asset.visibility == "timeline",
            Asset.is_trashed.is_(False),
        ),
    )


async def names(db: AsyncSession, account_ids: set[UUID]) -> dict[UUID, str]:
    """Account -> the name the user knows it by, for the mark "partner's photo"."""
    if not account_ids:
        return {}
    rows = await db.execute(
        select(Account.id, Account.name).where(Account.id.in_(list(account_ids)))
    )
    return {account_id: name for account_id, name in rows}


async def may_read(db: AsyncSession, account_id: UUID, asset: Asset) -> bool:
    """Whether the account may see the photo: its own, or a partner's it takes suggestions from."""
    if asset.account_id == account_id:
        return True
    found = await db.scalar(select(Asset.id).where(Asset.id == asset.id, readable(account_id)))
    return found is not None


async def count_theirs(db: AsyncSession, account_id: UUID, ids: list[UUID]) -> int:
    """How many of the photos are not the account's but its partners': an action on many
    photos leaves them as they are and says so."""
    if not ids:
        return 0
    count = await db.scalar(
        select(func.count())
        .select_from(Asset)
        .where(Asset.id.in_(ids), Asset.account_id != account_id)
    )
    return int(count or 0)
