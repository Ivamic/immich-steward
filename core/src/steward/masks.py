# SPDX-License-Identifier: AGPL-3.0-or-later
"""Masks of people, animals and vehicles before matching details (D-248, D-256).

A worker's `details` leaves out the points on the groups the account chose before it matches two
photos: points on a person or a dog seen on both photos are no sign of one place (measured on a
family library: all 32 wrong "confirmed" of 486 lay on people and animals). A pair compared with
masks is confirmed from fewer points (`details_masked_from`, 80) than one without
(`details_confirmed_from`, 100).

Each comparison keeps with which masks it was made (`DetailMatch.mask_key`). When the account's
masks change (or after an update, for the pairs compared before masks existed), `requeue` has the
pairs compared again where it can change anything: where one of the photos has any of the groups
(`AssetObjects`, the module `objects`), or where masks were used and are off now. The other pairs
only take the new key: without those groups in them their answer is the same to the bit.
"""

import logging
from collections import defaultdict
from collections.abc import Mapping
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy import and_, cast, exists, func, literal, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import JSONB, array
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql import ColumnElement

from steward import account_settings, worker_queue
from steward.models import Account, Asset, AssetObjects, DetailMatch, ModuleRun, Worker
from steward.updates import version_key

log = logging.getLogger(__name__)

GROUPS = ("person", "animal", "vehicle")
# Pixels the masks grow by, of the copy of 1024 px the details are matched at (measured: 6 and
# 12 differ by a couple of pairs, 6 loses fewer right ones).
GROW = 6
OFF = "off"
# Workers from this version mask; older ones get no comparisons while masks are on (D-256).
MASKING_WORKER = (0, 15, 0)
DETAILS = "details"
# Pairs looked at in one pass for each photo to queue: a photo was compared with up to twenty.
PAIRS_PER_PHOTO = 20
# Pairs given the key in one statement: the table is big (the lines of every pair).
SETTLE_BATCH = 50_000
# Pairs with fewer shared points take the key without being compared again (`recompute_from`).
RECOMPUTE_FROM = 50
# From this share of the photo under the groups there is next to no background: no place to
# find on it (D-248; 44 photos of 15 516 in the measure).
LITTLE_BACKGROUND = 0.75
# The colors of the groups in the picture of the masks (RGBA): the people red, the animals blue,
# the vehicles yellow, as in the measure; half transparent.
MASK_COLORS = {
    "person": (229, 62, 62, 120),
    "animal": (49, 120, 230, 120),
    "vehicle": (230, 180, 0, 120),
}


class Shared(NamedTuple):
    """What a pair of photos shares: the points that fit one geometry, and whether people,
    animals or vehicles were left out first."""

    inliers: int
    masked: bool


def groups_of(personal: Mapping[str, Any]) -> list[str]:
    if not personal["masks_enabled"]:
        return []
    return [g for g in GROUPS if g in (personal["masks_groups"] or [])]


def shown_groups(personal: Mapping[str, Any]) -> list[str]:
    """The groups that count for "little background": the ones chosen, people and animals when
    none is."""
    chosen = [g for g in GROUPS if g in (personal["masks_groups"] or [])]
    return chosen or ["person", "animal"]


def cover(groups: Mapping[str, Any], chosen: list[str]) -> float:
    """The share of the photo under the chosen groups (their masks do not overlap)."""
    return float(sum(float(groups.get(g, {}).get("cover", 0)) for g in chosen))


def little_background_sql(chosen: list[str]) -> ColumnElement[bool]:
    """SQL: the photo has next to no background (see LITTLE_BACKGROUND)."""
    share: ColumnElement[float] = literal(0.0)
    for group in chosen:
        share = share + func.coalesce(AssetObjects.groups[group]["cover"].as_float(), 0.0)
    return exists().where(AssetObjects.asset_id == Asset.id, share >= LITTLE_BACKGROUND)


def has_group_sql(group: str) -> ColumnElement[bool]:
    """SQL: the module `objects` found the group in the photo."""
    return exists().where(
        AssetObjects.asset_id == Asset.id, cast(AssetObjects.groups, JSONB).has_key(group)
    )


def picture(labels: bytes, chosen: list[str]) -> bytes:
    """The masks of the chosen groups as a half transparent PNG, the size of the label map. With
    Pillow alone: the core has no NumPy."""
    import io

    from PIL import Image

    values = {"person": 1, "animal": 2, "vehicle": 3}
    with Image.open(io.BytesIO(labels)) as opened:
        label = opened.convert("L")
    out = Image.new("RGBA", label.size, (0, 0, 0, 0))
    for group in chosen:
        value = values[group]
        where = label.point(lambda v, value=value: 255 if v == value else 0)
        out.paste(Image.new("RGBA", label.size, MASK_COLORS[group]), (0, 0), where)
    buffer = io.BytesIO()
    out.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def key_of(personal: Mapping[str, Any]) -> str:
    """With which masks the account's comparisons are made now: "person+animal:6", or "off"."""
    groups = groups_of(personal)
    return f"{'+'.join(groups)}:{GROW}" if groups else OFF


def param_of(personal: Mapping[str, Any]) -> dict[str, Any] | None:
    """What a worker is asked to leave out, or None."""
    groups = groups_of(personal)
    return {"groups": groups, "grow": GROW} if groups else None


def is_confirmed(shared: Shared | None, personal: Mapping[str, Any]) -> bool:
    if shared is None:
        return False
    least = personal["details_masked_from"] if shared.masked else personal["details_confirmed_from"]
    return shared.inliers >= int(least)


def enough(personal: Mapping[str, Any]) -> ColumnElement[bool]:
    """SQL: the pair of a `DetailMatch` row shares enough points to confirm."""
    return or_(
        and_(DetailMatch.masked.is_(True), DetailMatch.inliers >= personal["details_masked_from"]),
        and_(
            DetailMatch.masked.is_not(True),
            DetailMatch.inliers >= personal["details_confirmed_from"],
        ),
    )


def masking_worker(worker: Worker) -> bool:
    return version_key(worker.version)[:3] >= MASKING_WORKER


async def any_on(db: AsyncSession) -> bool:
    """Whether some account has masks on (the default): then older workers compare nothing."""
    for account_id in await db.scalars(select(Account.id)):
        if groups_of(await account_settings.get_all(db, account_id)):
            return True
    return False


def _has_any(column: Any, groups: list[str]) -> ColumnElement[bool]:
    """SQL: the groups of `AssetObjects` hold any of these (the `?|` of JSONB)."""
    found: ColumnElement[bool] = cast(column, JSONB).has_any(array(groups))
    return found


def stale(key: str) -> ColumnElement[bool]:
    """SQL: the pair was compared with other masks than `key` (or before masks existed). Written
    so that the index on the key serves it: the pairs with the key now are most of them."""
    return or_(
        DetailMatch.mask_key.is_(None), DetailMatch.mask_key < key, DetailMatch.mask_key > key
    )


def recompute_from(personal: Mapping[str, Any]) -> int:
    """Pairs with fewer shared points are not compared again: masks hardly ever bring a pair this
    weak up to "confirmed" (measured: 2 of 6 000 pairs below 50 points reached 80 with masks)."""
    return min(RECOMPUTE_FROM, int(personal["details_masked_from"]))


async def requeue(db: AsyncSession, room: int = 0) -> int:
    """Brings the comparisons to the masks of their accounts (see the module): pairs where it
    changes nothing take the key; of the others, the photos of up to `room` are queued to be
    compared again, the pairs with the most points first. The background pass of the module
    gives the room, out of what the workers take (`details.auto_enqueue`, D-273); with none,
    only the keys. Leaves alone what still waits for the module `objects` and photos already
    queued. Returns how many photos were queued."""
    queued = 0
    for account_id in list(await db.scalars(select(Account.id))):
        personal = await account_settings.get_all(db, account_id)
        queued += await _requeue_account(db, account_id, personal, room - queued)
    return queued


async def _requeue_account(
    db: AsyncSession, account_id: UUID, personal: dict[str, Any], room: int
) -> int:
    key = key_of(personal)
    groups = groups_of(personal)
    floor = recompute_from(personal)
    mine = select(Asset.id).where(Asset.account_id == account_id).scalar_subquery()
    in_account = DetailMatch.asset_id.in_(mine)

    async def settle(where: ColumnElement[bool]) -> int:
        """Gives the key to a batch of the pairs (the table is big: a batch per pass)."""
        batch = (
            select(DetailMatch.asset_id, DetailMatch.other_id)
            .where(in_account, stale(key), where)
            .limit(SETTLE_BATCH)
        )
        result = await db.execute(
            update(DetailMatch)
            .where(tuple_(DetailMatch.asset_id, DetailMatch.other_id).in_(batch))
            .values(mask_key=key, masked=None if key == OFF else DetailMatch.masked)
            .execution_options(synchronize_session=False)
        )
        return int(getattr(result, "rowcount", 0) or 0)

    first = aliased(AssetObjects)
    second = aliased(AssetObjects)
    # Too few points to be confirmed either way.
    settled = await settle(DetailMatch.inliers < floor)
    if key == OFF:
        # Masks off: the pairs compared without masks are what they would be now.
        settled += await settle(DetailMatch.masked.is_not(True))
        needs: ColumnElement[bool] = DetailMatch.masked.is_(True)
    else:
        # Neither photo shows any of the groups: the answer would be the same, to the bit.
        settled += await settle(
            and_(
                DetailMatch.masked.is_not(True),
                exists().where(
                    first.asset_id == DetailMatch.asset_id, ~_has_any(first.groups, groups)
                ),
                exists().where(
                    second.asset_id == DetailMatch.other_id, ~_has_any(second.groups, groups)
                ),
            )
        )
        needs = or_(
            DetailMatch.masked.is_(True),
            exists().where(first.asset_id == DetailMatch.asset_id, _has_any(first.groups, groups)),
            exists().where(
                second.asset_id == DetailMatch.other_id, _has_any(second.groups, groups)
            ),
        )
    await db.commit()
    if settled:
        log.info("masks: %d pairs took the key %s", settled, key)
    if room <= 0:
        return 0

    # Photos queued or being compared already wait for nothing: not even in the pairs looked at.
    busy = exists().where(
        ModuleRun.asset_id == DetailMatch.asset_id,
        ModuleRun.module_id == DETAILS,
        ModuleRun.status.in_(worker_queue.ACTIVE),
    )
    rows = (
        await db.execute(
            select(DetailMatch.asset_id, DetailMatch.other_id)
            .where(in_account, stale(key), DetailMatch.inliers >= floor, needs, ~busy)
            .order_by(DetailMatch.inliers.desc())
            .limit(room * PAIRS_PER_PHOTO)
        )
    ).all()
    again: dict[UUID, list[UUID]] = defaultdict(list)
    for asset_id, other_id in rows:
        again[asset_id].append(other_id)
    queued = 0
    for asset_id, others in again.items():
        if queued >= room:
            break
        asset = await db.get(Asset, asset_id)
        if asset is None:
            continue
        await worker_queue.enqueue_pairs(db, asset, DETAILS, others)
        queued += 1
    await db.commit()
    return queued


async def pending(db: AsyncSession, account_id: UUID) -> int:
    """Pairs of the account still to be compared again with its masks: the ones the next passes
    queue (pairs that would change nothing take the key without it, `requeue`)."""
    personal = await account_settings.get_all(db, account_id)
    key = key_of(personal)
    mine = select(Asset.id).where(Asset.account_id == account_id).scalar_subquery()
    count = await db.scalar(
        select(func.count())
        .select_from(DetailMatch)
        .where(
            DetailMatch.asset_id.in_(mine),
            stale(key),
            DetailMatch.inliers >= recompute_from(personal),
        )
    )
    return int(count or 0)
