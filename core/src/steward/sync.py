# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synchronization of assets and albums from Immich into the local database.

A full sync walks the whole library and removes local assets that Immich no longer returns.
An incremental sync only fetches assets changed since the previous sync; deletions are picked
up by the next full sync.
"""

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Table, bindparam, case, delete, func, null, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from steward import camera_clock, embeddings, locked, worker_queue
from steward.immich import ImmichClient, ImmichPermissionError
from steward.immich.models import ImmichAlbum, ImmichAsset
from steward.models import Account, Album, Asset, AssetAlbum, LockedFolder

# "hidden" are the video parts of live photos, "locked" is the locked folder (not accessible
# with API keys anyway).
SYNCED_VISIBILITIES = ("timeline", "archive")
# Photos of the locked folder (D-216): read with the Immich session, only while it is open.
LOCKED = "locked"
# A photo of an account with the locked folder connected that left the timeline and the archive
# while the folder was closed: maybe moved into the folder, maybe deleted. Hidden everywhere,
# like a locked photo, until the folder is opened again and the sync tells which.
MISSING = "missing"

# Overlap with the previous incremental sync, to tolerate clock skew between the servers.
INCREMENTAL_OVERLAP = timedelta(minutes=5)

ProgressCallback = Callable[[dict[str, Any]], Awaitable[None]]


@dataclass
class SyncStats:
    full: bool
    assets: int = 0
    removed: int = 0
    albums: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "full": self.full,
            "assets": self.assets,
            "removed": self.removed,
            "albums": self.albums,
        }


async def sync_account(
    db: AsyncSession,
    client: ImmichClient,
    account: Account,
    *,
    full: bool,
    on_progress: ProgressCallback | None = None,
    folder: LockedFolder | None = None,
    locked_client: ImmichClient | None = None,
) -> SyncStats:
    started = datetime.now(UTC)
    updated_after: datetime | None = None
    if full or account.synced_at is None:
        full = True
    else:
        updated_after = account.synced_at - INCREMENTAL_OVERLAP
    stats = SyncStats(full=full)
    # In the first sync every photo is new; after it, the ones that appear are.
    added_at = started if account.synced_at is not None else None

    # The locked photos, with the folder open: all of them on the first sync after opening and
    # with every full sync, so that a full sync sees every photo.
    passes: list[tuple[ImmichClient, str, datetime | None]] = [
        (client, visibility, updated_after) for visibility in SYNCED_VISIBILITIES
    ]
    locked_full = False
    if folder is not None and locked_client is not None:
        last = folder.synced_at
        locked_full = full or last is None
        after = None if full or last is None else last - INCREMENTAL_OVERLAP
        passes.append((locked_client, LOCKED, after))

    for source, visibility, after in passes:
        page: int | None = 1
        while page is not None:
            result = await source.search_assets(
                page=page,
                visibility=visibility,
                updated_after=after,
                with_deleted=True,
            )
            rows = [
                _asset_row(account, item, started) | {"added_at": added_at}
                for item in result.items
                if item.owner_id == account.immich_user_id
            ]
            changed = await _images_changed(db, account, rows)
            await _upsert_assets(db, rows)
            if changed:
                await worker_queue.forget_results(db, changed)
            await db.commit()
            stats.assets += len(rows)
            if on_progress is not None:
                await on_progress(stats.as_dict())
            page = result.next_page

    if full and (folder is None or locked_full):
        # Every photo was read: what was not is gone.
        removed = await db.execute(
            delete(Asset).where(Asset.account_id == account.id, Asset.synced_at < started)
        )
        stats.removed = removed.rowcount  # type: ignore[attr-defined]
    elif full:
        # The folder is connected but closed: its photos stay as they are, and a photo that
        # left the timeline and the archive may be in it now.
        unseen = (
            Asset.account_id == account.id,
            Asset.synced_at < started,
            Asset.visibility.in_(SYNCED_VISIBILITIES),
        )
        await db.execute(update(Asset).where(*unseen).values(visibility=MISSING))
    elif locked_full:
        # All the locked photos were read: those not seen left the folder for good.
        removed = await db.execute(
            delete(Asset).where(
                Asset.account_id == account.id,
                Asset.synced_at < started,
                Asset.visibility.in_((LOCKED, MISSING)),
            )
        )
        stats.removed = removed.rowcount  # type: ignore[attr-defined]
    if locked_full and folder is not None:
        folder.synced_at = started
    if stats.removed:
        await worker_queue.drop_orphan_jobs(db, account.id)

    # The camera clock of the photos with a zone name the sync could not tell by themselves.
    await camera_clock.settle(db, account.id, client, locked_client)
    await sync_stacks(db, client, account)
    stats.albums = await sync_albums(db, client, account, refresh_all=full)
    # Photos that got (or lost) a location in Immich join (or leave) the similar-photos search.
    await embeddings.refresh_located(db, account_id=account.id)

    account.synced_at = started
    if full:
        account.full_synced_at = started
    await db.commit()
    return stats


def duration_seconds(value: str | float | None) -> float | None:
    """Seconds of an Immich duration ("H:MM:SS.ffffff", or milliseconds as a number in newer
    Immich); None when there is none to read."""
    if not value:
        return None
    if isinstance(value, int | float):
        return value / 1000 if value > 0 else None
    try:
        hours, minutes, seconds = value.split(":")
        total = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    except ValueError:
        return None
    return total if total > 0 else None


def _asset_row(account: Account, item: ImmichAsset, synced_at: datetime) -> dict[str, Any]:
    exif = item.exif_info
    # Immich encodes the local wall-clock time as if it were UTC; drop the fake zone.
    shown = item.local_date_time.replace(tzinfo=None)
    taken = exif.date_time_original if exif else None
    time_zone = exif.time_zone if exif else None
    zone = camera_clock.kind(time_zone, shown, taken)
    return {
        "account_id": account.id,
        "immich_id": item.id,
        "type": item.type,
        "visibility": item.visibility,
        "is_trashed": item.is_trashed,
        "original_file_name": item.original_file_name,
        "file_created_at": item.file_created_at,
        # The camera clock: told by `_upsert_assets` and `camera_clock.settle` when Immich gave
        # the photo a zone name.
        "local_taken_at": shown,
        "immich_local_at": shown,
        "clock_zone": zone,
        "taken_at": taken,
        "time_zone": time_zone,
        "camera_make": exif.make if exif else None,
        "camera_model": exif.model if exif else None,
        "lens_model": exif.lens_model if exif else None,
        "width": item.width,
        "height": item.height,
        "duration_s": duration_seconds(item.duration) if item.type == "VIDEO" else None,
        "live_video_id": item.live_photo_video_id,
        "projection": exif.projection_type if exif else None,
        "latitude": exif.latitude if exif else None,
        "longitude": exif.longitude if exif else None,
        "city": exif.city if exif else None,
        "state": exif.state if exif else None,
        "country": exif.country if exif else None,
        "checksum": item.checksum,
        "thumbhash": item.thumbhash,
        "is_edited": item.is_edited,
        "immich_updated_at": item.updated_at,
        "synced_at": synced_at,
    }


async def _images_changed(
    db: AsyncSession, account: Account, rows: list[dict[str, Any]]
) -> list[UUID]:
    """Known assets whose thumbnails Immich has made anew since the last sync: rotated or
    edited, so the results of the worker modules no longer describe them."""
    new = {row["immich_id"]: row["thumbhash"] for row in rows}
    if not new:
        return []
    known = await db.execute(
        select(Asset.id, Asset.immich_id, Asset.thumbhash).where(
            Asset.account_id == account.id, Asset.immich_id.in_(new)
        )
    )
    return [
        asset_id for asset_id, immich_id, old in known if old is not None and new[immich_id] != old
    ]


# asyncpg takes at most 32767 arguments in one query: the values of a row (some 35) and the
# literals of the update, each repeated where the zone is (some hundreds), leave room for 500.
UPSERT_ROWS = 500


async def _upsert_assets(db: AsyncSession, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    # A page of the search (1000 photos) has more values than one query takes.
    for chunk in _chunks(rows, UPSERT_ROWS):
        await _upsert_chunk(db, chunk)


async def _upsert_chunk(db: AsyncSession, rows: list[dict[str, Any]]) -> None:
    statement = insert(Asset).values(rows)
    updated: dict[str, Any] = {
        column: statement.excluded[column]
        for column in rows[0]
        if column not in ("account_id", "immich_id", "added_at")
    }
    # What was known of the zone of a photo stays while its `dateTimeOriginal` does (D-322).
    table = cast(Table, Asset.__table__)
    zone = camera_clock.on_resync(
        table.c.clock_zone,
        table.c.taken_at,
        statement.excluded.clock_zone,
        statement.excluded.taken_at,
    )
    updated["clock_zone"] = zone
    # The clock Steward wrote the date of stays, whatever zone Immich shows it in now.
    updated["local_taken_at"] = case(
        (zone.in_((camera_clock.WRITTEN, camera_clock.FIXED)), table.c.local_taken_at),
        else_=camera_clock.clock_column(
            zone, statement.excluded.immich_local_at, statement.excluded.taken_at
        ),
    )
    # So does the shift it wrote with it (D-322, 3b); a date changed in Immich since drops it.
    updated["written_shift_s"] = case(
        (zone.in_((camera_clock.WRITTEN, camera_clock.FIXED)), table.c.written_shift_s),
        else_=null(),
    )
    await db.execute(
        statement.on_conflict_do_update(index_elements=["account_id", "immich_id"], set_=updated)
    )


async def sync_stacks(db: AsyncSession, client: ImmichClient, account: Account) -> None:
    """Which photos Immich keeps in a stack, and the one it shows for each: all the stacks come in
    one request, so every sync reads them whole (a stack made or taken apart does not always
    change `updatedAt` of its photos). Without stack.read no photo is in a stack."""
    try:
        stacks = await client.stacks()
    except ImmichPermissionError:
        stacks = None
    account.stacks_readable = stacks is not None
    wanted: dict[UUID, tuple[UUID | None, bool]] = {
        asset.id: (stack.id, asset.id == stack.primary_asset_id)
        for stack in stacks or ()
        for asset in stack.assets
    }
    known = await db.execute(
        select(Asset.immich_id, Asset.stack_id, Asset.stack_primary).where(
            Asset.account_id == account.id, Asset.stack_id.is_not(None)
        )
    )
    now = {immich_id: (stack_id, primary) for immich_id, stack_id, primary in known}
    changes = [
        {"immich": immich_id, "stack": stack[0], "primary": stack[1]}
        for immich_id, stack in wanted.items()
        if now.get(immich_id) != stack
    ] + [
        {"immich": immich_id, "stack": None, "primary": False}
        for immich_id in now
        if immich_id not in wanted
    ]
    if not changes:
        return
    # Many rows, each by its own values: the Core table runs it as one executemany.
    table = cast(Table, Asset.__table__)
    statement = (
        update(table)
        .where(table.c.account_id == account.id, table.c.immich_id == bindparam("immich"))
        .values(stack_id=bindparam("stack"), stack_primary=bindparam("primary"))
    )
    for chunk in _chunks(changes, 1000):
        await db.execute(statement, chunk)


async def sync_albums(
    db: AsyncSession, client: ImmichClient, account: Account, *, refresh_all: bool
) -> int:
    """The albums as Immich has them now; the photos of an album are read again only when it
    changed (or `refresh_all`). Also when the Albums page is opened."""
    remote = await client.albums()
    local = {
        album.immich_id: album
        for album in await db.scalars(select(Album).where(Album.account_id == account.id))
    }

    for gone in set(local) - {album.id for album in remote}:
        await db.delete(local.pop(gone))

    for item in remote:
        album = local.get(item.id)
        changed = album is None or album.immich_updated_at != item.updated_at
        if album is None:
            album = Album(account_id=account.id, immich_id=item.id)
            db.add(album)
        apply_album(album, item, account)
        await db.flush()
        if changed or refresh_all:
            await _sync_album_members(db, client, account, album, item)
    await db.commit()
    return len(remote)


def apply_album(album: Album, item: ImmichAlbum, account: Account) -> None:
    """Copies what Immich says about an album into the local row."""
    album.name = item.album_name
    album.asset_count = item.asset_count
    album.shared = item.shared
    album.immich_updated_at = item.updated_at
    album.role = item.role_of(account.immich_user_id) or "viewer"
    album.owner_name = item.owner.name if item.owner else None
    album.thumbnail_immich_id = item.album_thumbnail_asset_id
    album.start_date = item.start_date
    album.end_date = item.end_date


async def _sync_album_members(
    db: AsyncSession,
    client: ImmichClient,
    account: Account,
    album: Album,
    item: ImmichAlbum,
) -> None:
    immich_ids: list[UUID] = []
    page: int | None = 1
    while page is not None:
        result = await client.search_assets(page=page, album_id=item.id, with_exif=False)
        immich_ids.extend(asset.id for asset in result.items)
        page = result.next_page

    await db.execute(delete(AssetAlbum).where(AssetAlbum.album_id == album.id))
    for chunk in _chunks(immich_ids, 1000):
        asset_ids = await db.scalars(
            select(Asset.id).where(Asset.account_id == account.id, Asset.immich_id.in_(chunk))
        )
        rows = [{"asset_id": asset_id, "album_id": album.id} for asset_id in asset_ids]
        if rows:
            await db.execute(insert(AssetAlbum).values(rows).on_conflict_do_nothing())


def _chunks[T](items: list[T], size: int) -> Iterable[list[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


async def library_counts(db: AsyncSession, account: Account) -> dict[str, int]:
    """Asset counts shown on the home page (trashed assets excluded)."""
    live = (Asset.account_id == account.id, Asset.is_trashed.is_(False), locked.shown())
    row = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(Asset.type == "VIDEO"),
                func.count().filter(Asset.latitude.is_not(None)),
            ).where(*live)
        )
    ).one()
    albums = await db.scalar(
        select(func.count()).select_from(Album).where(Album.account_id == account.id)
    )
    total, videos, with_gps = row
    return {
        "assets": total,
        "videos": videos,
        "with_gps": with_gps,
        "without_gps": total - with_gps,
        "albums": albums or 0,
    }
