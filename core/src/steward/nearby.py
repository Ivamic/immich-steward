# SPDX-License-Identifier: AGPL-3.0-or-later
"""The account's own photos near a point, to match details with (D-318).

"Similar photos" picks the photos to compare a photo with by how alike they look in the whole
library; a photo taken from the other side of the street, in another season, or sharing only one
house with the photo is not among the first of them, though it was taken a few steps away. Given
a point (the one picked in the card, or the location of the photo) this takes the photos with a
location around it, the most alike first, as the street-level images are taken
(`steward.street`), and the `details` module of a worker compares the photo with them. Nothing
leaves the home network.
"""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import marks, partners, worker_queue
from steward.masks import Shared
from steward.models import Asset, DetailMatch, Embedding, LocationChange, ModuleRun
from steward.modules import similar
from steward.modules.time_neighbors import distance_m

MODULE_ID = "details"
# How far from the point the photos are taken, and how many of them, the most alike first.
RADIUS_M = 250.0
CANDIDATES = 10
# Read from the square around the circle, the most alike first, then cut to the circle: a corner
# of the square is a fifth of it.
POOL = 50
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
    # What the photo shares with it, None when the two were not compared; the pairs of points
    # seen from the photo (x, y in it, then in the other, 0..1 of the sides of the previews).
    shared: Shared | None = None
    lines: list[tuple[float, float, float, float]] | None = None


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


async def around(
    db: AsyncSession,
    asset: Asset,
    latitude: float,
    longitude: float,
    with_partners: bool = True,
    radius_m: float = RADIUS_M,
    limit: int = CANDIDATES,
) -> list[NearPhoto]:
    """The photos with a location within `radius_m` of the point, of the account and of the
    partners it takes suggestions from (`with_partners`, D-269): the most alike first (those
    without a vector after them, nearest first), with what the photo shares with each. A photo
    marked as showing no sign of a place, one in the locked folder or in the trash is left out."""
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
    ]
    # <#> is the negative inner product: the most alike first.
    distance = Embedding.vector.max_inner_product(query) if query is not None else None
    if distance is not None:
        columns.append((-distance).label("similarity"))
    statement = (
        select(*columns)
        .where(
            Asset.id != asset.id,
            partners.readable(asset.account_id, with_partners),
            Asset.is_trashed.is_(False),
            Asset.visibility.in_(("timeline", "archive")),
            Asset.type.in_(worker_queue.asset_types(MODULE_ID)),
            Asset.latitude.between(south, north),
            Asset.longitude.between(west, east),
            ~marks.is_marked(),
        )
        .limit(POOL)
    )
    if distance is not None:
        statement = statement.outerjoin(
            Embedding,
            and_(
                Embedding.asset_id == Asset.id,
                Embedding.module_id == similar.MODULE_ID,
                Embedding.region.is_(False),
            ),
        ).order_by(distance.asc().nulls_last(), Asset.id)
    else:
        statement = statement.order_by(Asset.id)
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
                similarity=row[8] if distance is not None else None,
                local_taken_at=row[5],
                version=row[6],
                estimated=bool(row[7]),
            )
        )
    found.sort(key=lambda p: (p.similarity is None, -(p.similarity or 0.0), p.distance_m))
    found = found[:limit]
    known = await compared(db, asset.id, [p.asset_id for p in found])
    for photo in found:
        if photo.asset_id in known:
            photo.shared, photo.lines = known[photo.asset_id]
    return found


async def compared(
    db: AsyncSession, asset_id: UUID, others: list[UUID]
) -> dict[UUID, tuple[Shared, list[tuple[float, float, float, float]]]]:
    """Of the given photos, those compared with the photo (in either direction: the answer is
    about the pair): what they share and the pairs of points seen from the photo."""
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
    found: dict[UUID, tuple[Shared, list[tuple[float, float, float, float]]]] = {}
    for match in rows:
        if match.asset_id == asset_id:
            other = match.other_id
            lines = [(a, b, c, d) for a, b, c, d in match.lines]
        else:
            other = match.asset_id
            lines = [(c, d, a, b) for a, b, c, d in match.lines]
        if other not in found or match.inliers > found[other][0].inliers:
            found[other] = (Shared(match.inliers, bool(match.masked)), lines)
    return found


async def compare(
    db: AsyncSession,
    asset: Asset,
    latitude: float,
    longitude: float,
    with_partners: bool = True,
) -> ModuleRun | None:
    """Queues the comparison of the photo with the photos near the point it was not compared
    with yet, ahead of the background; None when there is none left."""
    found = await around(db, asset, latitude, longitude, with_partners)
    fresh = [photo.asset_id for photo in found if photo.shared is None]
    if not fresh:
        return None
    return await worker_queue.enqueue_pairs(db, asset, MODULE_ID, fresh, worker_queue.PRIORITY_USER)
