# SPDX-License-Identifier: AGPL-3.0-or-later
"""M3: similar photos from the user's own library (MegaLoc; D-104…D-108).

Workers compute the vectors of the photos (`steward.embeddings`); the search runs here whenever
the suggestions are shown, so it always sees the library as it is now: new photos with a location
and the locations set since. The most similar photos with a location are grouped by place; each
group is a candidate at the spot of its most similar photo.
"""

import bisect
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, bindparam, exists, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from steward import account_settings, marks, partners
from steward.config import Settings
from steward.masks import Shared, enough, is_confirmed
from steward.models import (
    EMBEDDING_DIM,
    Asset,
    DetailMatch,
    Embedding,
    LocationChange,
    ModuleRun,
)
from steward.modules.base import Candidate
from steward.modules.time_neighbors import distance_m

MODULE_ID = "similar"
# Nearest by the sign bits first, then exact (D-108): 400 keeps the top 50 as the exact search.
POOL = 400
NEIGHBORS = 30
# Photos within this distance of the most similar one of a group belong to it.
JOIN_M = 1000.0
MIN_RADIUS_M = 100.0
MAX_CANDIDATES = 5
# Thumbnails shown per candidate.
MAX_EVIDENCE = 6

Curve = tuple[tuple[float, float], ...]

# Similarity of the best photo of a candidate -> how often such a candidate is right within 1 km.
# Measured on 15 516 photos with camera GPS of a family library (2026-10-21, photos taken within
# 2-24 h of the query excluded): below ~0.15 nearly never, from ~0.45 nine times out of ten.
# Used when there are too few neighbors to tell their spread.
CALIBRATION: Curve = (
    (0.10, 0.10),
    (0.15, 0.20),
    (0.18, 0.40),
    (0.22, 0.55),
    (0.27, 0.70),
    (0.35, 0.80),
    (0.45, 0.88),
    (0.55, 0.97),
)

# The spread of the most similar photos tells as much as their similarity (D-200, after SUE,
# Zaffar 2024): the root mean square distance of the `SPREAD_OF` most similar to their centroid.
# Measured on the same library (2026-11-06, the same photos left out): when they lie within
# `POINT_KM`, a suggestion of similarity 0.22-0.35 is right 81-89 % of the time; when they are
# farther apart, 44-52 %, whether by 2 km or by 50.
SPREAD_OF = 5
POINT_KM = 0.5
# From this spread the suggestions say that the view alone does not tell the place.
WIDE_KM = 10.0
CALIBRATION_POINT: Curve = (
    (0.10, 0.30),
    (0.15, 0.42),
    (0.18, 0.60),
    (0.22, 0.78),
    (0.27, 0.86),
    (0.35, 0.90),
    (0.45, 0.92),
    (0.55, 0.98),
)
CALIBRATION_SPREAD: Curve = (
    (0.10, 0.10),
    (0.15, 0.20),
    (0.18, 0.30),
    (0.22, 0.42),
    (0.27, 0.45),
    (0.35, 0.45),
    (0.45, 0.50),
    (0.55, 0.85),
)

# The score of a suggestion one of whose photos matches the photo point by point (the `details`
# module): such a suggestion was right within 1 km 95 % of the time, whatever its similarity
# (D-225; from how many points is a personal setting, `details_confirmed_from`).
CONFIRMED_SCORE = 0.95

# The vector is sent as text; Postgres needs its type to pick the operators and the index.
_QUERY = f"CAST(:query AS halfvec({EMBEDDING_DIM}))"
_SEARCH = text(
    f"""
    SELECT near.asset_id, -(near.vector <#> {_QUERY}) AS similarity,
        asset.latitude, asset.longitude, asset.local_taken_at, asset.original_file_name,
        EXISTS (
            SELECT 1 FROM location_change
            WHERE location_change.asset_id = asset.id AND location_change.status = 'applied'
        ) AS estimated,
        asset.thumbhash, asset.account_id
    FROM (
        SELECT asset_id, vector FROM embedding
        -- The account's photos and those of the partners it takes suggestions from (D-269),
        -- unless they are left out for this photo.
        WHERE located AND module_id = :module_id AND asset_id <> :asset_id
            AND (account_id = :account_id OR (:with_partners AND account_id IN (
                SELECT partner_id FROM partner_access
                WHERE partner_access.account_id = :account_id AND used
            )))
        ORDER BY binary_quantize(vector)::bit({EMBEDDING_DIM}) <~> binary_quantize({_QUERY})
        LIMIT :pool
    ) AS near
    JOIN asset ON asset.id = near.asset_id
    -- Photos of a group marked as trash tell nothing about the place (D-185). Here, not in the
    -- search above, so that the index stays usable: a photo of the pet finds only the pet, and
    -- gets no suggestion rather than whatever comes after it.
    WHERE NOT EXISTS (
        SELECT 1 FROM view_group_member AS member
        JOIN view_group ON view_group.id = member.group_id
        WHERE member.asset_id = near.asset_id AND view_group.trash AND member.role <> 'excluded'
    ) AND NOT EXISTS (
        SELECT 1 FROM view_photo_trash AS trashed WHERE trashed.asset_id = near.asset_id
    )
    -- Of a partner, only what Immich shows the account: the timeline, not the trash.
    AND (
        asset.account_id = :account_id
        OR (asset.visibility = 'timeline' AND NOT asset.is_trashed)
    )
    ORDER BY near.vector <#> {_QUERY}
    LIMIT :limit
    """
).bindparams(bindparam("query", type_=Embedding.vector.type))


@dataclass(frozen=True)
class Neighbor:
    asset_id: UUID
    similarity: float
    latitude: float
    longitude: float
    local_taken_at: datetime
    file_name: str
    # The location was written by this app, not recorded by a camera.
    estimated: bool
    # Changes with the thumbnails (`AssetItem.version`).
    version: str | None = None
    # Whose photo: the account's own or a partner's (D-269).
    account_id: UUID | None = None


def curve_of(spread: float | None) -> Curve:
    if spread is None:
        return CALIBRATION
    return CALIBRATION_POINT if spread < POINT_KM else CALIBRATION_SPREAD


def calibrated(similarity: float, spread: float | None = None) -> float:
    """Chance that a candidate whose best photo is this similar is right, given how far apart
    the most similar photos lie (km, `spread_km`; None when unknown)."""
    curve = curve_of(spread)
    points = [s for s, _ in curve]
    if similarity <= points[0]:
        return curve[0][1]
    if similarity >= points[-1]:
        return curve[-1][1]
    i = bisect.bisect_right(points, similarity)
    (s0, p0), (s1, p1) = curve[i - 1], curve[i]
    return p0 + (p1 - p0) * (similarity - s0) / (s1 - s0)


def spread_km(found: list[Neighbor]) -> float | None:
    """How far apart the `SPREAD_OF` most similar photos lie: the root mean square distance to
    their centroid, in km; None with fewer of them."""
    nearest = found[:SPREAD_OF]
    if len(nearest) < SPREAD_OF:
        return None
    latitude = sum(n.latitude for n in nearest) / len(nearest)
    longitude = sum(n.longitude for n in nearest) / len(nearest)
    squares = [distance_m(latitude, longitude, n.latitude, n.longitude) ** 2 for n in nearest]
    return math.sqrt(sum(squares) / len(squares)) / 1000


def spread_class(spread: float | None) -> str | None:
    """ "point", "apart" or "wide" for the card; None when the spread is not known."""
    if spread is None:
        return None
    return "point" if spread < POINT_KM else "apart" if spread < WIDE_KM else "wide"


async def neighbors(
    db: AsyncSession,
    run: ModuleRun,
    account_id: UUID,
    include_estimated: bool,
    with_partners: bool = True,
) -> list[Neighbor]:
    """The photos with a location most similar to the photo (or the part of it) of the run."""
    query = await db.scalar(select(Embedding.vector).where(Embedding.run_id == run.id))
    if query is None:
        return []
    return await search(
        db, query, account_id, run.asset_id, include_estimated, with_partners=with_partners
    )


async def search(
    db: AsyncSession,
    query: Any,
    account_id: UUID,
    asset_id: UUID,
    include_estimated: bool,
    limit: int = NEIGHBORS,
    with_partners: bool = True,
) -> list[Neighbor]:
    """The photos with a location of the account (and of its partners, `with_partners`) most
    similar to the vector, but the photo itself; most similar first."""
    # Filtering by account inside the index scan needs the iterative scan (pgvector 0.8).
    await db.execute(text(f"SET LOCAL hnsw.ef_search = {POOL}"))
    await db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    rows = await db.execute(
        _SEARCH,
        {
            "query": query,
            "account_id": account_id,
            "module_id": MODULE_ID,
            "asset_id": asset_id,
            "pool": POOL,
            "limit": limit,
            "with_partners": with_partners,
        },
    )
    found = [Neighbor(*row) for row in rows]
    return [n for n in found if include_estimated or not n.estimated]


async def confirmed_beyond(
    db: AsyncSession,
    run: ModuleRun,
    account_id: UUID,
    include_estimated: bool,
    found: list[Neighbor],
    personal: Mapping[str, Any],
    with_partners: bool = True,
) -> list[Neighbor]:
    """The photos with a location that share enough details with the photo (`enough`) but are
    not among the `found` most similar: compared with it as photos near a point
    (`steward.nearby`, D-318), they confirm a place the search by look alone does not reach.
    Most similar first; the same photos left out as by the search."""
    asset_id = run.asset_id
    shown = {n.asset_id for n in found}
    rows = await db.execute(
        select(DetailMatch.asset_id, DetailMatch.other_id).where(
            or_(DetailMatch.asset_id == asset_id, DetailMatch.other_id == asset_id),
            enough(personal),
        )
    )
    others = {second if first == asset_id else first for first, second in rows} - shown
    if not others:
        return []
    query = await db.scalar(select(Embedding.vector).where(Embedding.run_id == run.id))
    distance = Embedding.vector.max_inner_product(query) if query is not None else None
    columns: list[Any] = [
        Asset.id,
        Asset.latitude,
        Asset.longitude,
        Asset.local_taken_at,
        Asset.original_file_name,
        exists().where(LocationChange.asset_id == Asset.id, LocationChange.status == "applied"),
        Asset.thumbhash,
        Asset.account_id,
    ]
    if distance is not None:
        columns.append(-distance)
    statement = select(*columns).where(
        Asset.id.in_(list(others)),
        Asset.latitude.is_not(None),
        Asset.longitude.is_not(None),
        # A rough place is no reference for another (D-321).
        Asset.place_mark.is_(None),
        Asset.is_trashed.is_(False),
        partners.readable(account_id, with_partners),
        ~marks.is_marked(),
    )
    if distance is not None:
        statement = statement.outerjoin(
            Embedding,
            and_(
                Embedding.asset_id == Asset.id,
                Embedding.module_id == MODULE_ID,
                Embedding.region.is_(False),
            ),
        )
    beyond = [
        Neighbor(
            asset_id=row[0],
            similarity=float(row[8] or 0.0) if distance is not None else 0.0,
            latitude=row[1],
            longitude=row[2],
            local_taken_at=row[3],
            file_name=row[4],
            estimated=bool(row[5]),
            version=row[6],
            account_id=row[7],
        )
        for row in await db.execute(statement)
    ]
    beyond = [n for n in beyond if include_estimated or not n.estimated]
    return sorted(beyond, key=lambda n: (-n.similarity, str(n.asset_id)))


async def detail_inliers(
    db: AsyncSession, asset_id: UUID, others: list[UUID]
) -> dict[UUID, Shared]:
    """Photo -> what it shares with the given photo (the points and whether masks were used), of
    the photos compared with it (in either direction: the answer is about the pair)."""
    if not others:
        return {}
    rows = await db.execute(
        select(
            DetailMatch.asset_id, DetailMatch.other_id, DetailMatch.inliers, DetailMatch.masked
        ).where(
            or_(
                and_(DetailMatch.asset_id == asset_id, DetailMatch.other_id.in_(others)),
                and_(DetailMatch.other_id == asset_id, DetailMatch.asset_id.in_(others)),
            )
        )
    )
    found: dict[UUID, Shared] = {}
    for first, second, inliers, masked in rows:
        other = second if first == asset_id else first
        if other not in found or inliers > found[other].inliers:
            found[other] = Shared(inliers, bool(masked))
    return found


def candidates(
    found: list[Neighbor],
    taken_at: datetime,
    settings: Settings,
    details: Mapping[UUID, Shared] | None = None,
    personal: Mapping[str, Any] | None = None,
    partner_names: Mapping[UUID, str] | None = None,
    beyond: list[Neighbor] | None = None,
) -> list[Candidate]:
    """Groups the neighbors by place, best first; drops the groups below the display minimum.

    `beyond`: photos confirmed by details that are not among the most similar
    (`confirmed_beyond`): grouped after them, they do not change the spread of the photo.

    `details`: what the photo shares with the neighbors it was compared with. A group with a
    neighbor that shares enough points (`masks.is_confirmed`: 100 by default, 80 when people and
    animals were left out first) is confirmed: it is placed at that neighbor, scored
    `CONFIRMED_SCORE` at least, and goes before the groups that are not.
    """
    details = details or {}
    personal = dict(account_settings.DEFAULTS) | dict(personal or {})
    groups: list[list[Neighbor]] = []
    for neighbor in [*found, *(beyond or [])]:  # most similar first
        for group in groups:
            seed = group[0]
            if distance_m(seed.latitude, seed.longitude, neighbor.latitude, neighbor.longitude) <= (
                JOIN_M
            ):
                group.append(neighbor)
                break
        else:
            groups.append([neighbor])

    apart = spread_km(found)
    result = []
    for group in groups:
        score = calibrated(group[0].similarity, apart)
        seed = group[0]
        # Stable: among equals the more similar stays first.
        closest = max(
            group,
            key=lambda n: (
                is_confirmed(details.get(n.asset_id), personal),
                details[n.asset_id].inliers if n.asset_id in details else 0,
            ),
        )
        confirmed = is_confirmed(details.get(closest.asset_id), personal)
        if confirmed:
            score = max(score, CONFIRMED_SCORE)
            seed = closest
            group = [closest, *(n for n in group if n is not closest)]
        if score < settings.similar_min_confidence:
            continue
        spread = max(
            distance_m(seed.latitude, seed.longitude, n.latitude, n.longitude) for n in group
        )
        result.append(
            Candidate(
                latitude=seed.latitude,
                longitude=seed.longitude,
                score=round(score, 4),
                radius_m=round(max(spread, MIN_RADIUS_M)),
                kind="similar",
                evidence={
                    "neighbors": [
                        _evidence(
                            n, taken_at, details.get(n.asset_id), personal, partner_names or {}
                        )
                        for n in group[:MAX_EVIDENCE]
                    ],
                    # The photo shares enough points with the first neighbor (`details`).
                    "confirmed": confirmed,
                    # Of the photo, not of the candidate: the same for all of them.
                    "spread_km": None if apart is None else round(apart, 1),
                    "spread": spread_class(apart),
                },
            )
        )
    result.sort(key=lambda candidate: not candidate.evidence["confirmed"])
    return result[:MAX_CANDIDATES]


def _evidence(
    neighbor: Neighbor,
    taken_at: datetime,
    shared: Shared | None,
    personal: Mapping[str, Any],
    partner_names: Mapping[UUID, str],
) -> dict[str, object]:
    return {
        # A partner's photo: whose (D-269); None for the account's own.
        "partner": partner_names.get(neighbor.account_id) if neighbor.account_id else None,
        # Points shared with the photo; None when the two were not compared. Whether people,
        # animals or vehicles were left out first, and whether that confirms the place.
        "details": shared.inliers if shared else None,
        "masked": shared.masked if shared else None,
        "confirmed": is_confirmed(shared, personal),
        "asset_id": str(neighbor.asset_id),
        "file_name": neighbor.file_name,
        "similarity": round(neighbor.similarity, 3),
        "local_taken_at": neighbor.local_taken_at.isoformat(),
        "delta_s": (neighbor.local_taken_at - taken_at).total_seconds(),
        "estimated": neighbor.estimated,
        "version": neighbor.version,
    }


async def suggest(
    db: AsyncSession,
    run: ModuleRun,
    account_id: UUID,
    taken_at: datetime,
    settings: Settings,
    with_partners: bool = True,
) -> list[Candidate]:
    found = await neighbors(db, run, account_id, settings.similar_include_estimated, with_partners)
    personal = await account_settings.get_all(db, account_id)
    # The details were compared on the whole photos: they say nothing about a part.
    details = None
    beyond: list[Neighbor] = []
    if run.region is None:
        beyond = await confirmed_beyond(
            db, run, account_id, settings.similar_include_estimated, found, personal, with_partners
        )
        details = await detail_inliers(db, run.asset_id, [n.asset_id for n in [*found, *beyond]])
    others = {
        n.account_id for n in [*found, *beyond] if n.account_id and n.account_id != account_id
    }
    names = await partners.names(db, others)
    return candidates(found, taken_at, settings, details, personal, names, beyond)
