# SPDX-License-Identifier: AGPL-3.0-or-later
"""The account's own photos near a point, to match details with (D-318).

"Similar photos" picks the photos to compare a photo with by how alike they look in the whole
library; a photo taken from the other side of the street, in another season, or sharing only one
house with the photo is not among the first of them, though it was taken a few steps away. Given
a point (the one picked in the card, or the location of the photo) this takes the photos with a
location around it, nearest first, as the street-level images are taken (`steward.street`), and
the `details` module of a worker compares the photo with them a batch at a time. The nearest, not
the most alike: the most alike were compared already among the similar photos. Nothing leaves
the home network.
"""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import locked, marks, masks, partners, worker_queue
from steward.masks import Shared
from steward.models import Asset, DetailMatch, Embedding, LocationChange, ModuleRun
from steward.modules import similar
from steward.modules.time_neighbors import distance_m

MODULE_ID = "details"
# How far from the point the photos are taken, and how many of those not compared yet at a time
# (the account's settings `nearby_radius_m` and `nearby_batch`).
RADIUS_M = 250.0
BATCH = 25
# Read from the square around the circle, nearest first, then cut to the circle.
POOL = 500
# Photos about as far from the point: the most alike of them first.
STEP_M = 10.0
# From this similarity a photo is "alike": those go first, the others (another room, the inside
# of the house instead of its yard: about as near when the point is put by eye) after them, not
# left out. Low on purpose: a photo sharing one wall with this one, its view else another place,
# was 0.119 with 119 points; the next room, 0.002-0.07. The pairs compared among the similar
# photos say little here: they were chosen as alike (1 % of those of one scene below 0.186).
ALIKE_FROM = 0.10
EARTH_M = 6_371_000.0


@dataclass
class NearPhoto:
    asset_id: UUID
    # Whose photo: the account's own or a partner's (D-269).
    account_id: UUID
    file_name: str
    latitude: float
    longitude: float
    distance_m: float
    # How alike the two look (`similar`), None when either has no vector yet.
    similarity: float | None
    local_taken_at: datetime
    # Changes with the thumbnails (`AssetItem.version`).
    version: str | None
    # The location was written by this app, not recorded by a camera.
    estimated: bool
    # In the locked folder: listed only while it is open.
    locked: bool = False
    # What the photo shares with it, None when the two were not compared; the pairs of points
    # seen from the photo (x, y in it, then in the other, 0..1 of the sides of the previews).
    shared: Shared | None = None
    lines: list[tuple[float, float, float, float]] | None = None
    # Compared with other masks than the account's now (or before masks existed), with enough
    # points that the masks may change the answer: compared again with the next batch, without
    # waiting for the background pass (`masks.requeue`).
    stale: bool = False
    # Among the first: alike enough (`ALIKE_FROM`), or the photo has no vector to tell.
    alike: bool = True


def square(latitude: float, longitude: float, radius_m: float) -> tuple[float, float, float, float]:
    """South, west, north, east of the square around the point."""
    dlat = math.degrees(radius_m / EARTH_M)
    dlon = dlat / max(math.cos(math.radians(latitude)), 0.01)
    return (latitude - dlat, longitude - dlon, latitude + dlat, longitude + dlon)


async def vector_of(db: AsyncSession, asset_id: UUID) -> Any:
    """The vector of the whole photo (`similar`), None before the module ran on it."""
    return await db.scalar(
        select(Embedding.vector).where(
            Embedding.asset_id == asset_id,
            Embedding.module_id == similar.MODULE_ID,
            Embedding.region.is_(False),
        )
    )


@dataclass
class Around:
    # The photos compared with the photo already, then the next batch of those not compared yet.
    photos: list[NearPhoto]
    # The photos within the radius, and of them those not compared yet beyond the batch.
    total: int
    left: int


async def around(
    db: AsyncSession,
    asset: Asset,
    latitude: float,
    longitude: float,
    with_partners: bool = True,
    radius_m: float = RADIUS_M,
    batch: int = BATCH,
    mask_key: str = masks.OFF,
    recheck_from: int = masks.RECOMPUTE_FROM,
) -> Around:
    """The photos with a location within `radius_m` of the point, of the account and of the
    partners it takes suggestions from (`with_partners`, D-269), those alike first (`ALIKE_FROM`),
    then the others, each nearest first: every one
    compared with the photo already, with what the two share, and the `batch` nearest of the
    others (about as far: the most alike first) — those compared with other masks than
    `mask_key` count among them. A photo marked as showing no sign of a place,
    one in the trash, or in the locked folder while it is closed, is left out."""
    south, west, north, east = square(latitude, longitude, radius_m)
    query = await vector_of(db, asset.id)
    columns: list[Any] = [
        Asset.id,
        Asset.account_id,
        Asset.original_file_name,
        Asset.latitude,
        Asset.longitude,
        Asset.local_taken_at,
        Asset.thumbhash,
        exists().where(LocationChange.asset_id == Asset.id, LocationChange.status == "applied"),
        Asset.visibility,
    ]
    # <#> is the negative inner product.
    alike = Embedding.vector.max_inner_product(query) if query is not None else None
    if alike is not None:
        columns.append((-alike).label("similarity"))
    # Nearest first on the plane of the point: as the circle for a few kilometres.
    stretch = math.cos(math.radians(latitude))
    near = func.power(Asset.latitude - latitude, 2) + func.power(
        (Asset.longitude - longitude) * stretch, 2
    )
    statement = (
        select(*columns)
        .where(
            Asset.id != asset.id,
            partners.readable(asset.account_id, with_partners),
            Asset.is_trashed.is_(False),
            # The locked folder too while it is open, as everywhere it is shown.
            locked.shown(),
            Asset.type.in_(worker_queue.asset_types(MODULE_ID)),
            Asset.latitude.between(south, north),
            Asset.longitude.between(west, east),
            # A rough place says nothing of what is near the point (D-321).
            Asset.place_mark.is_(None),
            ~marks.is_marked(),
        )
        .order_by(near, Asset.id)
        .limit(POOL)
    )
    if alike is not None:
        statement = statement.outerjoin(
            Embedding,
            and_(
                Embedding.asset_id == Asset.id,
                Embedding.module_id == similar.MODULE_ID,
                Embedding.region.is_(False),
            ),
        )
    found: list[NearPhoto] = []
    for row in await db.execute(statement):
        away = distance_m(latitude, longitude, row[3], row[4])
        if away > radius_m:
            continue
        found.append(
            NearPhoto(
                asset_id=row[0],
                account_id=row[1],
                file_name=row[2],
                latitude=row[3],
                longitude=row[4],
                distance_m=away,
                similarity=row[9] if alike is not None else None,
                local_taken_at=row[5],
                version=row[6],
                estimated=bool(row[7]),
                locked=row[8] == "locked",
            )
        )
    if query is not None:
        for photo in found:
            photo.alike = photo.similarity is not None and photo.similarity >= ALIKE_FROM
    found.sort(
        key=lambda p: (
            not p.alike,
            int(p.distance_m // STEP_M),
            p.similarity is None,
            -(p.similarity or 0.0),
            p.distance_m,
        )
    )
    known = await compared(db, asset.id, [p.asset_id for p in found])
    for photo in found:
        if photo.asset_id in known:
            photo.shared, photo.lines, key = known[photo.asset_id]
            photo.stale = (
                mask_key != masks.OFF and key != mask_key and photo.shared.inliers >= recheck_from
            )
    fresh = [p for p in found if p.shared is None or p.stale]
    chosen = {p.asset_id for p in fresh[:batch]}
    return Around(
        photos=[p for p in found if p.shared is not None or p.asset_id in chosen],
        total=len(found),
        left=max(0, len(fresh) - batch),
    )


Lines = list[tuple[float, float, float, float]]


async def compared(
    db: AsyncSession, asset_id: UUID, others: list[UUID]
) -> dict[UUID, tuple[Shared, Lines, str | None]]:
    """Of the given photos, those compared with the photo (in either direction: the answer is
    about the pair): what they share, the pairs of points seen from the photo, and with which
    masks (`DetailMatch.mask_key`)."""
    if not others:
        return {}
    rows = await db.scalars(
        select(DetailMatch).where(
            or_(
                and_(DetailMatch.asset_id == asset_id, DetailMatch.other_id.in_(others)),
                and_(DetailMatch.other_id == asset_id, DetailMatch.asset_id.in_(others)),
            )
        )
    )
    found: dict[UUID, tuple[Shared, Lines, str | None]] = {}
    for match in rows:
        if match.asset_id == asset_id:
            other = match.other_id
            lines = [(a, b, c, d) for a, b, c, d in match.lines]
        else:
            other = match.asset_id
            lines = [(c, d, a, b) for a, b, c, d in match.lines]
        if other not in found or match.inliers > found[other][0].inliers:
            found[other] = (Shared(match.inliers, bool(match.masked)), lines, match.mask_key)
    return found


async def compare(
    db: AsyncSession,
    asset: Asset,
    latitude: float,
    longitude: float,
    with_partners: bool = True,
    radius_m: float = RADIUS_M,
    batch: int = BATCH,
    mask_key: str = masks.OFF,
    recheck_from: int = masks.RECOMPUTE_FROM,
) -> ModuleRun | None:
    """Queues the comparison of the photo with the next batch of the photos near the point it was
    not compared with yet (or with other masks), ahead of the background; None when there is
    none left."""
    found = await around(
        db, asset, latitude, longitude, with_partners, radius_m, batch, mask_key, recheck_from
    )
    fresh = [p.asset_id for p in found.photos if p.shared is None or p.stale][:batch]
    if not fresh:
        return None
    return await worker_queue.enqueue_pairs(db, asset, MODULE_ID, fresh, worker_queue.PRIORITY_USER)
