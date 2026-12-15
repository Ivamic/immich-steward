# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the camera clock showed when a photo was taken (D-322), whatever zone Immich gave it.

Immich reads the time of a photo from its file: with the zone the camera wrote (`UTC+2`), or
the one it works out from the location and the GPS time in the file (`Europe/Rome`). A photo
that gets its location later (in Immich, from Steward, from any app writing to Immich) and has
no zone of its own is moved instead: Immich takes its clock for UTC and shows it in the zone of
the place, 19:34 becoming 21:34 in Rome. Its photos then mix with those of the other cameras,
and with those of the same camera without a location.

Immich keeps the clock of such a photo in `dateTimeOriginal`. A zone name alone does not tell
whether the photo was moved (checked on a test library: no camera model tells it either; it
depends on where the location came from). So the sync tells it, in this order:
1. by what it saw of the photo before: no zone (then it was moved), or a zone of the file (then
   the time Immich shows is right), while `dateTimeOriginal` stays;
2. by the clock in the name of the file (`IMG_20221016_162144.jpg`), when it has one;
3. by the date in the original file, read from its first bytes, when the API key may download:
   the same as `dateTimeOriginal` of Immich, the time it shows being another, means moved.
When none of these tells, the time Immich shows is kept. A photo whose file cannot be read (no
`asset.download`) is looked at again by the next syncs.

The rule follows how Immich moves the photos (see the live test in `test_immich_live_write.py`).
"""

import asyncio
import logging
import re
import struct
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from PIL import Image
from sqlalchemy import ColumnElement, Table, and_, bindparam, case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from steward.immich import ImmichClient, ImmichError, ImmichPermissionError
from steward.models import Asset

log = logging.getLogger(__name__)

# The time Immich shows is right: the zone is the one of the file.
FILE = "file"
# No zone: Immich shows the clock as it was.
NONE = "none"
# Immich moved the clock to the zone of the location: the clock is in `dateTimeOriginal`.
GPS = "gps"
# A zone name that moves nothing (UTC+0 at the place then): the clock is the same either way.
SAME = "same"
# Steward wrote the date with the offset of the zone of the location (`steward.time_fix`): the
# time Immich shows is the clock again, the moment only taken for it, not known.
WRITTEN = "written"
# The user set the date right (D-335): `local_taken_at` is the time of the day it was taken,
# no clock to shift; the sync keeps it whatever Immich shows.
FIXED = "fixed"
# Nothing tells, the file read too: the time Immich shows is kept. (None: not told yet, kept
# as Immich shows it until the sync can read the file.)
UNKNOWN = "unknown"

# The zone Immich has is the one of the file: the time shown is the time of the place.
ZONED = (FILE,)

# A zone Immich read from the file: an offset ("UTC+2", "UTC-03:30") or UTC itself.
_OFFSET = re.compile(r"UTC([+-]\d{1,2}(:\d\d)?)?")
# The clock in the name of a file, as phones write it: 20221016_162144, 20221016-162144.
_NAME_CLOCK = re.compile(r"(?<!\d)((?:19|20)\d\d)(\d\d)(\d\d)[_-]?(\d\d)(\d\d)(\d\d)(?!\d)")
# How far two times of the same photo may be apart (the name is written when it is saved).
SLACK = timedelta(seconds=5)
# The EXIF of a JPEG is in its first 64 KB; that of a HEIC comes a little later.
HEAD_BYTES = 256 * 1024
# The start of the EXIF data (TIFF, big or little endian), in a JPEG or a HEIC alike.
_TIFF = re.compile(rb"Exif\x00\x00(?:MM\x00\x2a|II\x2a\x00)")
# The photos whose originals the API key reads; those of the locked folder are read with its
# session, while it is open (`LOCKED`).
READABLE = ("timeline", "archive")
LOCKED = "locked"
# Originals read by one sync at most (the rest by the next ones), and at once.
FILES_PER_SYNC = 500
FILES_AT_ONCE = 4


def kind(time_zone: str | None, local: datetime, taken: datetime | None) -> str | None:
    """What the zone of a photo tells by itself: FILE, NONE, SAME, or None when the sync has to
    find out (a zone name, and a time Immich moved)."""
    if time_zone is None:
        return NONE
    if _OFFSET.fullmatch(time_zone):
        return FILE
    if taken is None or local == naive_utc(taken):
        return SAME
    return None


def naive_utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


def clock_in_name(name: str) -> datetime | None:
    found = _NAME_CLOCK.search(name)
    if found is None:
        return None
    try:
        year, month, day, hour, minute, second = (int(part) for part in found.groups())
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def clock_in_file(head: bytes) -> datetime | None:
    """`DateTimeOriginal` of the EXIF in the first bytes of a file, None when there is none."""
    found = _TIFF.search(head)
    if found is None:
        return None
    try:
        exif = Image.Exif()
        exif.load(head[found.start() :])
        value = exif.get_ifd(0x8769).get(0x9003)
        if not value:
            return None
        return datetime.strptime(str(value).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
    except (ValueError, SyntaxError, OSError, struct.error):
        return None


def moment(zone: str | None, taken: datetime | None) -> datetime | None:
    """When the photo was taken, in UTC without a zone, where it is known: its zone is the one
    of its file (D-322, step 3). Others have only the clock of their camera."""
    return naive_utc(taken) if zone in ZONED and taken is not None else None


# How far the time of the day may lie from the clock of a photo with its moment known: the
# zones of the Earth are 26 hours apart, the day of a journey seldom more than half that.
ZONE_SLACK = timedelta(hours=14)


def offsets_by_date(photos: Iterable[tuple[datetime, datetime | None]]) -> dict[date, int]:
    """The offset of the time of each day from UTC, in seconds: the middle one of the photos
    (clock, moment) with a moment known taken that day by their clock."""
    found: dict[date, list[int]] = defaultdict(list)
    for at, when in photos:
        if when is not None:
            found[at.date()].append(round((at - when).total_seconds() / 60) * 60)
    return {day: sorted(of)[len(of) // 2] for day, of in found.items()}


def lay(at: datetime, when: datetime | None, shift_s: int, offsets: dict[date, int]) -> datetime:
    """The time of the day a photo is laid on: its moment in the zone of the day of its clock
    when the moment is known (a phone that changed its zone on the way stays in order), else
    its clock; plus the shift of its camera."""
    if when is not None and at.date() in offsets:
        return when + timedelta(seconds=offsets[at.date()] + shift_s)
    return at + timedelta(seconds=shift_s)


def clock(zone: str | None, shown: datetime, taken: datetime | None) -> datetime:
    """The camera clock of a photo: `dateTimeOriginal` when Immich moved it, otherwise as
    Immich shows it."""
    return naive_utc(taken) if zone == GPS and taken is not None else shown


def on_resync(old_zone: Any, old_taken: Any, new_zone: Any, new_taken: Any) -> ColumnElement[Any]:
    """The zone of a photo the sync has seen before: what its new state tells, or else what was
    known of it, while `dateTimeOriginal` stays."""
    same = old_taken.is_not_distinct_from(new_taken)
    return case(
        # The date set right stays, whatever Immich does with its own.
        (old_zone == FIXED, FIXED),
        # The offset Steward wrote reads as a zone of the file: it is only taken for one.
        (and_(same, old_zone == WRITTEN), WRITTEN),
        (new_zone.is_not(None), new_zone),
        (and_(same, old_zone.in_((NONE, GPS))), GPS),
        (and_(same, old_zone.in_((FILE, UNKNOWN))), old_zone),
        else_=None,
    )


def clock_column(zone: Any, shown: Any, taken: Any) -> ColumnElement[Any]:
    """`clock` in SQL."""
    return case(
        (and_(zone == GPS, taken.is_not(None)), func.timezone("UTC", taken)),
        else_=shown,
    )


def by_clock(found: datetime | None, shown: datetime, taken: datetime) -> str | None:
    """What a clock found elsewhere (the name of the file, the file itself) tells: the time
    Immich shows is right (FILE), or the clock is its `dateTimeOriginal` (GPS)."""
    if found is None:
        return None
    if abs(found - shown) <= SLACK:
        return FILE
    if abs(found - naive_utc(taken)) <= SLACK:
        return GPS
    return None


async def settle(
    db: AsyncSession,
    account_id: UUID,
    client: ImmichClient | None = None,
    locked_client: ImmichClient | None = None,
) -> int:
    """Tells the zone of the photos of an account the sync could not tell by themselves (with
    `client`, by their files too; those of the locked folder with `locked_client`, the session of
    the open folder); those it cannot read stay for the next sync. Returns how many were told."""
    rows: Sequence[Any] = (
        await db.execute(
            select(
                Asset.id,
                Asset.immich_id,
                Asset.type,
                Asset.visibility,
                Asset.original_file_name,
                Asset.immich_local_at,
                Asset.taken_at,
                Asset.clock_zone,
            )
            .where(
                Asset.account_id == account_id,
                Asset.clock_zone.is_(None),
            )
            .order_by(Asset.immich_local_at.desc())
        )
    ).all()
    if not rows:
        return 0
    zones: dict[UUID, str] = {}
    unread = []
    unread_locked = []
    for row in rows:
        zone = (
            by_clock(clock_in_name(row.original_file_name), row.immich_local_at, row.taken_at)
            if row.taken_at is not None
            else None
        )
        if zone is not None:
            zones[row.id] = zone
        elif row.taken_at is None or row.type != "IMAGE":
            zones[row.id] = UNKNOWN  # no file to read a date from
        elif row.visibility in READABLE:
            unread.append(row)
        elif row.visibility == LOCKED:
            unread_locked.append(row)
    if client is not None and unread:
        zones |= await _by_files(client, unread[:FILES_PER_SYNC])
    if locked_client is not None and unread_locked:
        zones |= await _by_files(locked_client, unread_locked[:FILES_PER_SYNC])
    changes = [
        {
            "row_id": row.id,
            "zone": zones[row.id],
            "clock": clock(zones[row.id], row.immich_local_at, row.taken_at),
        }
        for row in rows
        if row.id in zones
    ]
    if changes:
        # Many rows, each by its own values: the Core table runs it as one executemany.
        table = cast(Table, Asset.__table__)
        statement = (
            update(table)
            .where(table.c.id == bindparam("row_id"))
            .values(clock_zone=bindparam("zone"), local_taken_at=bindparam("clock"))
        )
        await db.execute(statement, changes)
    return len(zones)


async def _by_files(client: ImmichClient, rows: Sequence[Any]) -> dict[UUID, str]:
    """The zones told by the dates in the originals read; none when the key may not download."""
    told: dict[UUID, str] = {}
    gate = asyncio.Semaphore(FILES_AT_ONCE)
    refused = False

    async def read(row: Any) -> None:
        nonlocal refused
        async with gate:
            if refused:
                return
            try:
                head = await client.original_head(row.immich_id, HEAD_BYTES)
            except ImmichPermissionError:
                refused = True
                return
            except ImmichError as exc:
                log.info("cannot read the original of %s: %s", row.immich_id, exc)
                return
        told[row.id] = by_clock(clock_in_file(head), row.immich_local_at, row.taken_at) or UNKNOWN

    await asyncio.gather(*(read(row) for row in rows))
    return told
