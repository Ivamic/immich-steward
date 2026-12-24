# SPDX-License-Identifier: AGPL-3.0-or-later
"""Actions on several photos chosen in the gallery (D-149): suggestions for them, one location
for all (undone together), skip / not applicable, and turning them in Immich in the background."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from steward import day as days
from steward import (
    details,
    embeddings,
    jobs,
    location_clear,
    locations,
    locked,
    module_display,
    partners,
    rotation,
    selection,
    time_fix,
    view_groups,
)
from steward.api.assets import (
    CandidateItem,
    ModuleSuggestions,
    TrackPointItem,
    _immich,
    _thresholds,
    _tier,
)
from steward.api.library import JobOut
from steward.dates import DateMark, is_fixed, set_mark
from steward.deps import (
    CurrentAccount,
    DbDep,
    ImmichFactoryDep,
    SecretBoxDep,
    SettingsDep,
    get_secret_box,
)
from steward.errors import ApiError
from steward.models import Asset, Job, ViewFolder, ViewGroup
from steward.place_marks import PlaceMark
from steward.worker_queue import PRIORITY_USER

router = APIRouter(prefix="/selection")

# Far more than anyone chooses by hand; keeps a request bounded.
MAX_ASSETS = 2000

AssetIds = Annotated[list[UUID], Field(min_length=1, max_length=MAX_ASSETS)]


class SelectionIn(BaseModel):
    ids: AssetIds
    # The group the photos were chosen in: its places are suggested too.
    group_id: UUID | None = None
    # Or the folder: the places of all its groups (D-201).
    folder_id: UUID | None = None


class SelectionLocation(BaseModel):
    ids: AssetIds
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    # Also the photos that already have a location.
    overwrite: bool = False
    # How exact the point is (D-321), kept in Steward only; None: exact.
    place_mark: PlaceMark | None = None


class LocationWritten(BaseModel):
    # None when nothing was written (all had a location already).
    batch_id: UUID | None
    written: int
    skipped_located: int
    # Photos of partners among the chosen ones: never changed (D-269).
    skipped_partner: int = 0


class BatchUndoIn(BaseModel):
    batch_id: UUID


class BatchUndone(BaseModel):
    undone: int
    changed: int
    failed: int


class SelectionReview(BaseModel):
    ids: AssetIds
    status: Literal["new", "skipped", "not_applicable"]


class ReviewChanged(BaseModel):
    changed: int


class SelectionPlaceMark(BaseModel):
    ids: AssetIds
    # None: the locations are exact.
    mark: PlaceMark | None


class SelectionDateMark(BaseModel):
    ids: AssetIds
    # None: the dates are as recorded.
    mark: DateMark | None
    # The date set right for all of them (D-335); a date only keeps the time of day of each.
    fixed_at: datetime | None = None


class SelectionRotate(BaseModel):
    ids: AssetIds
    # Clockwise, on top of how each photo is shown now.
    turn: Literal[90, 180, 270]
    # From the list of turned photos: each is turned only while the list offers it with this turn.
    turned: bool = False


async def _own_assets(db: DbDep, account: CurrentAccount, ids: list[UUID]) -> list[Asset]:
    """The chosen photos of the account, in the order of their time."""
    assets = list(
        await db.scalars(
            select(Asset)
            .where(Asset.id.in_(ids), Asset.account_id == account.id)
            .order_by(Asset.local_taken_at, Asset.id)
        )
    )
    if not assets:
        raise ApiError(404, "asset_not_found")
    for asset in assets:
        await locked.check_shown(db, asset)
    return assets


@router.post("/suggestions")
async def suggestions(
    body: SelectionIn, account: CurrentAccount, db: DbDep, settings: SettingsDep
) -> list[ModuleSuggestions]:
    """Suggestions from what is already known: no module is run (D-149)."""
    assets = await _own_assets(db, account, body.ids)

    def confident(module_id: str, score: float) -> bool:
        return score >= _thresholds(module_id, settings)[2]

    group_photos = None
    if body.group_id is not None:
        group = await db.get(ViewGroup, body.group_id)
        if group is None or group.account_id != account.id:
            raise ApiError(404, "group_not_found")
        group_photos = await view_groups.photos_of(db, group.id)
    elif body.folder_id is not None:
        folder = await db.get(ViewFolder, body.folder_id)
        if folder is None or folder.account_id != account.id:
            raise ApiError(404, "folder_not_found")
        group_photos = [asset for asset, _ in await view_groups.folder_photos(db, folder.id)]
    blocks = await selection.suggest(db, account.id, assets, settings, confident, group_photos)
    displays = await module_display.get(db, account.id)
    order = {d.module: i for i, d in enumerate(displays)}
    hidden = {d.module for d in displays if d.hidden}
    result = []
    for block in blocks:
        _, weak_below, confident_from = _thresholds(block.module, settings)
        result.append(
            ModuleSuggestions(
                module=block.module,
                version=block.version,
                color=block.color,
                shape=block.shape,
                candidates=[
                    CandidateItem(
                        rank=rank,
                        tier=_tier(c.score, weak_below, confident_from)
                        if block.module
                        not in (selection.GROUP_ID, selection.SELECTION_ID, "time_neighbors")
                        else "normal",
                        **vars(c),
                    )
                    for rank, c in enumerate(block.result.candidates, start=1)
                ],
                track=[TrackPointItem(**vars(p)) for p in block.result.track],
                cameras=[],
                note=block.result.note,
                key=block.module,
                hidden=block.module in hidden,
            )
        )
    # The places of the group and the chosen photos' own locations first, then the modules in
    # the order of the account.
    first = {selection.GROUP_ID: -2, selection.SELECTION_ID: -1}
    await locked.mask_sources(db, account, result)
    return sorted(result, key=lambda b: first.get(b.module, order.get(b.module, len(order))))


@router.post("/location")
async def set_location(
    body: SelectionLocation,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> LocationWritten:
    """Writes one location to the chosen photos (FR-23); undone together with `/location/undo`.
    Photos of partners among them are left as they are, and counted (D-269)."""
    assets = await _own_assets(db, account, body.ids)
    skipped_partner = await partners.count_theirs(db, account.id, body.ids)
    async with _immich(settings, factory, box, account, db, assets) as client:
        written = await locations.write_batch(
            db,
            client,
            assets,
            body.latitude,
            body.longitude,
            overwrite=body.overwrite,
            tag=settings.estimated_tag,
            place_mark=body.place_mark,
        )
    if written.batch_id is not None:
        located = await locations.batch_assets(db, account.id, written.batch_id)
        await details.after_location(db, located)
        await time_fix.queue(db, located)
    return LocationWritten(
        batch_id=written.batch_id,
        written=written.written,
        skipped_located=written.skipped_located,
        skipped_partner=skipped_partner,
    )


@router.post("/location/undo")
async def undo_location(
    body: BatchUndoIn,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> BatchUndone:
    batch = await locations.batch_assets(db, account.id, body.batch_id)
    async with _immich(settings, factory, box, account, db, batch) as client:
        undone = await locations.undo_batch(
            db, client, account.id, body.batch_id, tag=settings.estimated_tag
        )
    await details.after_location(db, batch)
    await time_fix.queue(db, batch)
    return BatchUndone(undone=undone.undone, changed=undone.changed, failed=undone.failed)


# A whole day at once, as many photos as the Day shows: undone as one.
DayIds = Annotated[list[UUID], Field(min_length=1, max_length=days.MOST)]


class ClearPreviewIn(BaseModel):
    ids: DayIds


class ClearPreviewOut(BaseModel):
    # Of the photos: with a location, and with one set in Steward.
    located: int
    steward: int


class ClearIn(BaseModel):
    ids: DayIds
    # Always chosen by the user, never taken for granted (D-356): only the locations set in
    # Steward, or all but those the camera recorded.
    what: location_clear.What
    # The page of the Day it is asked for on.
    day: date | None = None


class ClearedOut(BaseModel):
    batch_id: UUID | None
    # Without a location now; with the one the camera recorded, or the one before Steward's.
    emptied: int
    restored: int
    # Left as they were: not set in Steward, or recorded by the camera.
    kept: int
    failed: int


class LatestClearOut(BaseModel):
    batch_id: UUID
    at: datetime
    photos: int


@router.post("/location/clear/preview")
async def preview_clear(
    body: ClearPreviewIn, account: CurrentAccount, db: DbDep
) -> ClearPreviewOut:
    """How many locations a clear is about, nothing written."""
    assets = await _own_assets(db, account, body.ids)
    located, steward = await location_clear.count(db, assets)
    return ClearPreviewOut(located=located, steward=steward)


@router.post("/location/clear")
async def clear_location(
    body: ClearIn,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> ClearedOut:
    """Takes the locations away from the chosen photos of the account (D-356); undone together
    with `/location/clear/undo`."""
    assets = await _own_assets(db, account, body.ids)
    async with _immich(settings, factory, box, account, db, assets) as client:
        done = await location_clear.clear(
            db, client, account.id, assets, body.what, tag=settings.estimated_tag, day=body.day
        )
    if done.changed:
        await details.after_location(db, done.changed)
        await time_fix.queue(db, done.changed)
    return ClearedOut(
        batch_id=done.batch_id,
        emptied=done.emptied,
        restored=done.restored,
        kept=done.kept,
        failed=done.failed,
    )


@router.get("/location/clear/latest")
async def latest_clear(day: date, account: CurrentAccount, db: DbDep) -> LatestClearOut | None:
    """The last clear asked for on this day that can still be undone."""
    found = await location_clear.latest(db, account.id, day)
    if found is None:
        return None
    batch_id, at, photos = found
    return LatestClearOut(batch_id=batch_id, at=at, photos=photos)


@router.post("/location/clear/undo")
async def undo_clear(
    body: BatchUndoIn,
    account: CurrentAccount,
    db: DbDep,
    settings: SettingsDep,
    factory: ImmichFactoryDep,
    box: SecretBoxDep,
) -> BatchUndone:
    batch = await location_clear.batch_assets(db, account.id, body.batch_id)
    for asset in batch:
        await locked.check_shown(db, asset)
    async with _immich(settings, factory, box, account, db, batch) as client:
        undone = await location_clear.undo(
            db, client, account.id, body.batch_id, tag=settings.estimated_tag
        )
    await details.after_location(db, batch)
    await time_fix.queue(db, batch)
    return BatchUndone(undone=undone.undone, changed=undone.changed, failed=undone.failed)


@router.put("/review")
async def set_review(body: SelectionReview, account: CurrentAccount, db: DbDep) -> ReviewChanged:
    """Marks the chosen photos as skipped / not applicable, or returns them to the to-do list."""
    assets = await _own_assets(db, account, body.ids)
    changed = [a for a in assets if a.review_status != body.status]
    for asset in changed:
        asset.review_status = body.status
    await db.commit()
    return ReviewChanged(changed=len(changed))


@router.put("/place-mark")
async def set_place_mark(
    body: SelectionPlaceMark, account: CurrentAccount, db: DbDep
) -> ReviewChanged:
    """Says how exact the locations of the chosen photos are (D-321); those without a location
    and the photos of partners are left as they are."""
    assets = await _own_assets(db, account, body.ids)
    changed = [a for a in assets if a.latitude is not None and a.place_mark != body.mark]
    for asset in changed:
        asset.place_mark = body.mark
    await embeddings.refresh_located(db, account_id=account.id)
    await db.commit()
    return ReviewChanged(changed=len(changed))


@router.put("/date-mark")
async def set_date_mark(
    body: SelectionDateMark, account: CurrentAccount, db: DbDep
) -> ReviewChanged:
    """Marks the dates of the chosen photos wrong or rough (D-320), or as recorded again; the
    photos of partners are left as they are."""
    assets = await _own_assets(db, account, body.ids)
    changed = [
        a for a in assets if a.date_mark != body.mark or body.fixed_at is not None or is_fixed(a)
    ]
    for asset in changed:
        set_mark(asset, body.mark, body.fixed_at)
    await db.commit()
    return ReviewChanged(changed=len(changed))


# The job needs Immich and the secret key: without them the request fails at once.
@router.post("/rotate", dependencies=[Depends(get_secret_box)])
async def rotate(body: SelectionRotate, account: CurrentAccount, db: DbDep) -> JobOut:
    """Turns the chosen photos in Immich in the background (videos are left as they are); the
    job tells the progress. Photos already in a rotate job are left out (`busy`): turns would
    add up."""
    assets = await _own_assets(db, account, body.ids)
    ids = [a.id for a in assets]
    job = Job(
        kind=jobs.ROTATE,
        account_id=account.id,
        payload={"asset_ids": [str(i) for i in ids], "turn": body.turn, "claimed": True},
        priority=PRIORITY_USER,
    )
    db.add(job)
    await db.flush()
    # One transaction with the job: the runner never sees it before its photos are claimed.
    images = {a.id for a in assets if a.type == "IMAGE"}
    claimed = await rotation.claim(db, job, [i for i in ids if i in images])
    job.payload = job.payload | {"busy": len(images - claimed), "turned": body.turned}
    await db.commit()
    return JobOut.of(job)


@router.get("/jobs/{job_id}")
async def job(job_id: UUID, account: CurrentAccount, db: DbDep) -> JobOut:
    found = await db.get(Job, job_id)
    if found is None or found.account_id != account.id or found.kind != jobs.ROTATE:
        raise ApiError(404, "job_not_found")
    return JobOut.of(found)
