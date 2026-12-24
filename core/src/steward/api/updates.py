# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether a newer release of the app is out, and the switch of the check (`steward.updates`).
The switch is for the whole installation; until there are roles, any account may change it."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

import httpx2
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from steward import __version__, updates, whats_new
from steward.deps import CurrentAccount, DbDep

router = APIRouter(prefix="/updates")


def get_update_transport(request: Request) -> httpx2.AsyncBaseTransport | None:
    transport: httpx2.AsyncBaseTransport | None = request.app.state.update_transport
    return transport


UpdateTransportDep = Annotated[httpx2.AsyncBaseTransport | None, Depends(get_update_transport)]


class NewsOut(BaseModel):
    version: str
    # Language -> points in plain text; English is always there.
    items: dict[str, list[str]]
    # Seen by the account; those of a newer release never are.
    seen: bool


class UpdatesOut(BaseModel):
    enabled: bool
    current: str
    latest: str | None
    newer: bool
    # Release notes of the latest release.
    url: str | None
    checked_at: datetime | None
    error: str | None
    # What is new in the versions after the running one, and in it and those before (from the
    # app itself); the newest first.
    news: list[NewsOut]
    installed_news: list[NewsOut]

    @classmethod
    async def of(
        cls, state: updates.UpdateState, db: AsyncSession, account_id: UUID
    ) -> "UpdatesOut":
        seen = await whats_new.seen(db, account_id)
        return cls(
            enabled=state.enabled,
            current=__version__,
            latest=state.latest,
            newer=state.newer,
            url=state.url,
            checked_at=state.checked_at,
            error=state.error,
            news=[NewsOut(version=n.version, items=n.items, seen=False) for n in state.newer_news],
            installed_news=[
                NewsOut(version=n.version, items=n.items, seen=whats_new.is_seen(n, seen))
                for n in whats_new.installed(__version__)
            ],
        )


class UpdatesIn(BaseModel):
    enabled: bool


@router.get("")
async def get_updates(account: CurrentAccount, db: DbDep) -> UpdatesOut:
    return await UpdatesOut.of(await updates.load(db), db, account.id)


@router.put("")
async def set_updates(
    body: UpdatesIn, account: CurrentAccount, db: DbDep, transport: UpdateTransportDep
) -> UpdatesOut:
    state = await updates.set_enabled(db, body.enabled)
    if state.enabled:
        state = await updates.check_if_due(db, transport)
    return await UpdatesOut.of(state, db, account.id)


@router.post("/check")
async def check_now(
    account: CurrentAccount, db: DbDep, transport: UpdateTransportDep
) -> UpdatesOut:
    """Checks at once, also while the automatic check is off."""
    return await UpdatesOut.of(await updates.check(db, transport), db, account.id)


@router.post("/seen")
async def mark_seen(account: CurrentAccount, db: DbDep) -> UpdatesOut:
    """The account has seen what is new in the running version: not offered again, on any device."""
    await whats_new.mark_seen(db, account.id, __version__)
    return await UpdatesOut.of(await updates.load(db), db, account.id)
