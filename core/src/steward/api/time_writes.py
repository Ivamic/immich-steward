# SPDX-License-Identifier: AGPL-3.0-or-later
"""The time of the photos of a camera written in Immich with the shift of its clock, by a button
of the Day after a preview, and undone (`steward.time_write`, D-322 3b)."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from steward import time_write
from steward.deps import CurrentAccount, DbDep
from steward.errors import ApiError

router = APIRouter(prefix="/time-writes")


class RangeIn(BaseModel):
    """The account's own camera, over a range of its clock (either end open)."""

    camera: str = Field(max_length=512)
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    def clock(self) -> tuple[datetime | None, datetime | None]:
        return (
            self.valid_from.replace(tzinfo=None) if self.valid_from else None,
            self.valid_to.replace(tzinfo=None) if self.valid_to else None,
        )


class DayCountOut(BaseModel):
    day: date
    count: int


class SampleOut(BaseModel):
    asset_id: UUID
    file_name: str
    # As Immich shows it now, and once written.
    now: datetime
    then: datetime


class PreviewOut(BaseModel):
    count: int
    days: list[DayCountOut]
    samples: list[SampleOut]
    # Left out, by why: videos, rough (date marked), changed (in Immich), written (already with
    # this shift), no_shift.
    skipped: dict[str, int]


class QueuedOut(BaseModel):
    batch_id: UUID | None = None
    queued: int = 0


class LatestOut(BaseModel):
    batch_id: UUID
    written: int
    undone: int
    # write | undo while a job works on the batch.
    working: str | None
    progress: dict[str, Any] | None
    # The last done to it, and what it did.
    action: str | None
    result: dict[str, Any] | None
    error: str | None
    at: datetime | None


class UndoIn(BaseModel):
    batch_id: UUID | None = None
    # One photo of a batch (from its card).
    write_id: UUID | None = None


@router.post("/preview")
async def preview(body: RangeIn, account: CurrentAccount, db: DbDep) -> PreviewOut:
    """What a write would do, nothing written."""
    found = await time_write.plan(db, account.id, body.camera, *body.clock())
    return PreviewOut.model_validate(time_write.preview(found))


@router.post("")
async def write(body: RangeIn, account: CurrentAccount, db: DbDep) -> QueuedOut:
    """Queues the write; the photos are taken as they are when it runs."""
    found = await time_write.plan(db, account.id, body.camera, *body.clock())
    if not found.writes:
        return QueuedOut()
    batch_id = await time_write.queue_write(db, account.id, body.camera, *body.clock())
    return QueuedOut(batch_id=batch_id, queued=len(found.writes))


@router.get("/latest")
async def latest(camera: str, account: CurrentAccount, db: DbDep) -> LatestOut | None:
    """The last write of the account's camera, if any."""
    found = await time_write.latest(db, account.id, camera)
    return LatestOut.model_validate(found) if found is not None else None


@router.post("/undo")
async def undo(body: UndoIn, account: CurrentAccount, db: DbDep) -> QueuedOut:
    """Queues putting back the dates of a batch, or of one photo."""
    if body.batch_id is None and body.write_id is None:
        raise ApiError(422, "time_write_undo_invalid")
    queued = await time_write.queue_undo(db, account.id, body.batch_id, body.write_id)
    return QueuedOut(batch_id=body.batch_id, queued=queued)
