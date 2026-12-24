# SPDX-License-Identifier: AGPL-3.0-or-later
"""ORM models."""

import uuid
from datetime import UTC, date, datetime
from typing import Any, ClassVar

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, REAL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSON().with_variant(JSONB(), "postgresql"),
    }


class AppSetting(Base):
    """A setting of the whole installation, not of one account (`steward.updates` and later
    others), stored as JSON."""

    __tablename__ = "app_setting"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]]
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class AccountSetting(Base):
    """A personal setting of an account (`steward.account_settings`), stored as JSON."""

    __tablename__ = "account_setting"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]]
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Account(Base):
    """An Immich user who has signed in to the app."""

    __tablename__ = "account"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    immich_user_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    name: Mapped[str]
    email: Mapped[str]
    # Encrypted with steward.crypto.SecretBox; never sent to the browser.
    api_key_encrypted: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_login_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Start times of the last successful syncs; incremental syncs continue from `synced_at`.
    synced_at: Mapped[datetime | None]
    full_synced_at: Mapped[datetime | None]
    # The key may read the Immich stacks (the optional permission stack.read), as the last sync
    # found; without it no photo is known to be in a stack.
    stacks_readable: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class PartnerAccess(Base):
    """A user of the app whose photos the account may read: they share them with it through the
    partner sharing of Immich (D-269). Kept as Immich last said (`steward.partners.refresh`);
    their photos with a location are suggestions for the account's own, never changed."""

    __tablename__ = "partner_access"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    partner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    # The user may leave a partner's photos out of the suggestions.
    used: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    checked_at: Mapped[datetime] = mapped_column(default=utcnow)


class LockedFolder(Base):
    """The Immich locked folder of an account, connected through an Immich session (an API key
    never opens it, D-216): the session token, and whether the folder is open now."""

    __tablename__ = "locked_folder"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    # Encrypted with steward.crypto.SecretBox, like the API key; never sent to the browser.
    session_encrypted: Mapped[str] = mapped_column(Text)
    connected_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Opened with the PIN code at; None: closed.
    opened_at: Mapped[datetime | None]
    # The last click or key press of the user in the app while open: the idle timer.
    active_at: Mapped[datetime | None]
    # Start of the last full sync of the locked photos; None: the next sync with the folder
    # open reads them all (after every opening: photos may have left the folder meanwhile).
    synced_at: Mapped[datetime | None]
    # Wrong PIN codes in a row; Immich does not limit them, the app does.
    failed_pins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    blocked_until: Mapped[datetime | None]


class AuthSession(Base):
    __tablename__ = "auth_session"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]


class Asset(Base):
    """Local copy of the Immich asset fields the app works with."""

    __tablename__ = "asset"
    __table_args__ = (
        UniqueConstraint("account_id", "immich_id"),
        Index("ix_asset_account_local_taken_at", "account_id", "local_taken_at"),
        # The moments, for "Nearby in time" of the gallery by them (D-327).
        Index("ix_asset_account_taken_at", "account_id", "taken_at"),
        Index("ix_asset_turning_job", "turning_job_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    immich_id: Mapped[uuid.UUID]
    type: Mapped[str] = mapped_column(String(16))
    visibility: Mapped[str] = mapped_column(String(16))
    is_trashed: Mapped[bool] = mapped_column(Boolean, default=False)
    original_file_name: Mapped[str]
    file_created_at: Mapped[datetime]
    # Wall-clock time of capture without a time zone: what the camera clock showed. Immich may
    # show another one, moved to the zone of the location (`steward.camera_clock`, D-322).
    local_taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    # The time as Immich shows it (its `localDateTime`); the camera clock when not given.
    immich_local_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=lambda context: context.get_current_parameters()["local_taken_at"],
    )
    # How the camera clock was told from it: see `steward.camera_clock`; None until the sync
    # has looked at the photo.
    clock_zone: Mapped[str | None] = mapped_column(String(16))
    # The shift of the camera clock Steward wrote into the date in Immich (D-322, 3b): Immich
    # shows the clock plus this; the clock above stays the camera's. None: not written.
    written_shift_s: Mapped[int | None] = mapped_column(Integer)
    # Absolute capture time, when EXIF has it.
    taken_at: Mapped[datetime | None]
    time_zone: Mapped[str | None] = mapped_column(String(64))
    camera_make: Mapped[str | None]
    camera_model: Mapped[str | None]
    lens_model: Mapped[str | None]
    # As Immich shows the photo: turned by its EXIF orientation, and after its edits.
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    # How long a video plays, in seconds; None for a photo.
    duration_s: Mapped[float | None] = mapped_column(Float)
    # The Immich id of the video part of a Live Photo (kept hidden by Immich, not synced).
    live_video_id: Mapped[uuid.UUID | None]
    # How the photo is projected, as Immich reads it from its metadata: EQUIRECTANGULAR for a
    # 360 degree photo; None for a flat one.
    projection: Mapped[str | None] = mapped_column(String(32))
    # The Immich stack the photo is in (`GET /stacks`, read by every sync), and whether it is the
    # one Immich shows for the stack; None: in no stack, or the stacks cannot be read.
    stack_id: Mapped[uuid.UUID | None]
    stack_primary: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    city: Mapped[str | None]
    state: Mapped[str | None]
    country: Mapped[str | None]
    checksum: Mapped[str | None]
    # Immich's hash of the thumbnails: a new one means a new image for the modules.
    thumbhash: Mapped[str | None] = mapped_column(String(100))
    # Has edits in Immich (rotation, crop): its images are asked for as edited.
    is_edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    immich_updated_at: Mapped[datetime]
    # Start time of the sync run that last saw this asset; a full sync removes older rows.
    synced_at: Mapped[datetime]
    # When a sync first saw it, if not in the first sync of the account: a new photo, which
    # automatic runs take before the rest of the library.
    added_at: Mapped[datetime | None]
    # The user's decision about this asset; not touched by sync. See REVIEW_STATUSES.
    review_status: Mapped[str] = mapped_column(String(16), default="new", server_default="new")
    # The user's word on the date the photo was taken (D-320), not touched by sync: "wrong", or
    # right only to the "day", "month" or "year"; None: as recorded. A photo with one is no
    # neighbor in time of another (`steward.dates`).
    date_mark: Mapped[str | None] = mapped_column(String(8))
    # The date set right by the user (D-335; `clock_zone` is then "fixed" and `local_taken_at`
    # the date set): the clock and its zone before, to put back.
    date_fixed_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    date_fixed_zone: Mapped[str | None] = mapped_column(String(16))
    # The user's word on how exact its location is (D-321): known only to the "country",
    # "region", "city" or "district"; None: exact. A photo with one is no reference for the
    # place of another, but for the time: with the circle of its level (`steward.place_marks`).
    place_mark: Mapped[str | None] = mapped_column(String(8))
    # The rotate job that turns the photo in Immich: while it is queued or running, the photo is
    # taken into no other turn and leaves the list of turned photos (`steward.rotation`).
    turning_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("job.id", ondelete="SET NULL")
    )


# new: waiting for a location; skipped: "come back later"; not_applicable: a location makes no
# sense (screenshot, document scan) and the photo never shows up in the to-do list again.
REVIEW_STATUSES = ("new", "skipped", "not_applicable")


class LocationChange(Base):
    """A location written to Immich by the app; the history behind undo (FR-51)."""

    __tablename__ = "location_change"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), index=True
    )
    # Coordinates in Immich right before the write; None when there were none.
    prev_latitude: Mapped[float | None] = mapped_column(Float)
    prev_longitude: Mapped[float | None] = mapped_column(Float)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    # manual, or the id of the module whose suggestion was accepted.
    source: Mapped[str] = mapped_column(String(32))
    # This write added the "estimated" tag, so undoing it removes the tag.
    tag_added: Mapped[bool] = mapped_column(Boolean, default=False)
    # applied | undone | cleared (taken away with others by `LocationClear`)
    status: Mapped[str] = mapped_column(String(16), default="applied")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    undone_at: Mapped[datetime | None]
    # Set on the way or a track of the Day: the shift of the clock of its camera then (D-337).
    # The Day offers to set it again only once that shift changed, not when the ways joined did.
    clock_shift_s: Mapped[int | None]
    # The changes of one write to several photos, undone together.
    batch_id: Mapped[uuid.UUID | None] = mapped_column(index=True)


class LocationClear(Base):
    """A location taken away from a photo (D-356), and what is needed to put it back. The photos
    cleared at once share `batch_id`."""

    __tablename__ = "location_clear"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(index=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), index=True
    )
    # The page of the Day it was asked for on, which offers to undo it.
    day: Mapped[date | None] = mapped_column(Date)
    # The location taken away, and how exact it was.
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    place_mark: Mapped[str | None] = mapped_column(String(8))
    # What Immich had after it: none, the place of the camera, or the one before Steward's.
    left_latitude: Mapped[float | None] = mapped_column(Float)
    left_longitude: Mapped[float | None] = mapped_column(Float)
    # The `LocationChange`s it made "cleared", and whether the "estimated" tag went with them.
    change_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    untagged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    undone_at: Mapped[datetime | None]


class Album(Base):
    __tablename__ = "album"
    __table_args__ = (UniqueConstraint("account_id", "immich_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    immich_id: Mapped[uuid.UUID]
    name: Mapped[str]
    asset_count: Mapped[int] = mapped_column(Integer)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    immich_updated_at: Mapped[datetime]
    # The account's role in the album: owner, editor (may add and remove photos) or viewer.
    role: Mapped[str] = mapped_column(String(16), default="owner", server_default="owner")
    # The name of the user who owns the album, as Immich gives it (another user's for an album
    # shared with the account).
    owner_name: Mapped[str | None]
    # Immich id of the cover photo, possibly another user's in a shared album.
    thumbnail_immich_id: Mapped[uuid.UUID | None]
    # Taken times of the earliest and the latest photo, as Immich counts them.
    start_date: Mapped[datetime | None]
    end_date: Mapped[datetime | None]


class AssetAlbum(Base):
    __tablename__ = "asset_album"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    album_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("album.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class Worker(Base):
    """A process that runs ML modules for the core, possibly on another machine."""

    __tablename__ = "worker"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Chosen by the worker (host name by default); registering again under it reuses the row.
    name: Mapped[str] = mapped_column(String(100), unique=True)
    modules: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    device: Mapped[str] = mapped_column(String(100))
    version: Mapped[str] = mapped_column(String(32))
    registered_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    # False after the worker said goodbye; any later request brings it back.
    online: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Random id of the running worker process (new at every start), to tell two computers that
    # use the same name apart. Workers before 0.2.3 send none.
    instance_id: Mapped[uuid.UUID | None]
    # What the worker says it is doing (`worker_queue.WORKER_STATES`), about which module and
    # since when. Older workers say nothing.
    state: Mapped[str | None] = mapped_column(String(16))
    state_module: Mapped[str | None] = mapped_column(String(32))
    state_since: Mapped[datetime | None]
    # Modules turned off for this worker on the Processing page: it gets no jobs of them. Kept by
    # its name across restarts.
    disabled_modules: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), default=list, server_default="[]"
    )

    # When it gets background jobs (`steward.schedule`): 7 days of 24 hour bits, Monday first,
    # by the clock of the server; None: always.
    schedule: Mapped[list[int] | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    # The last summary of its cache (`api.worker.CacheSummary` and when it came, D-264); None
    # from workers before 0.16.
    cache: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )

    @property
    def enabled_modules(self) -> list[str]:
        """The modules it runs and may get jobs of."""
        return [m for m in self.modules if m not in (self.disabled_modules or [])]


class ModulePause(Base):
    """A worker module whose background runs are paused: workers get no such jobs, none are
    queued automatically. Runs started by hand still go. `worker_queue.ALL_MODULES` pauses all."""

    __tablename__ = "module_pause"

    module_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    paused_at: Mapped[datetime] = mapped_column(default=utcnow)
    # The pause ends by itself then; None: until resumed.
    until: Mapped[datetime | None]


class ModuleDisplay(Base):
    """Where the suggestions of a module stand in the photo card of an account, and whether they
    are shown (`steward.module_display`). Hiding only hides: the module still runs."""

    __tablename__ = "module_display"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    module_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)


class MapSourceSetting(Base):
    """A satellite imagery source of the map as an account set it up (`steward.map_sources`):
    switched on (= the account agrees to the provider's terms), its API key, the own count of
    tiles and what the provider said about the key."""

    __tablename__ = "map_source_setting"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Encrypted with steward.crypto.SecretBox, like the Immich key.
    api_key_encrypted: Mapped[str | None] = mapped_column(Text)
    # A token to read the usage from the provider (MapTiler service token); never sent to the
    # browser, used by the core only.
    usage_token_encrypted: Mapped[str | None] = mapped_column(Text)
    # The own count of tiles starts here (reset by hand or on `reset_day` every month).
    counted_since: Mapped[datetime] = mapped_column(default=utcnow)
    # Day of the month the provider starts a new period on; None: reset by hand only.
    reset_day: Mapped[int | None] = mapped_column(Integer)
    # `map_sources.KEY_PROBLEMS`, as the key check or the tiles in the browser saw it.
    key_problem: Mapped[str | None] = mapped_column(String(16))
    key_problem_at: Mapped[datetime | None]
    # The last usage the provider reported (`map_sources.ProviderUsage` fields).
    provider_usage: Mapped[dict[str, Any] | None]


class AssetDirection(Base):
    """Which way the camera looked when the photo was taken (D-236, D-245): kept here, as Immich
    has no field for it. Not touched by a sync; the image turned in Immich does not change it."""

    __tablename__ = "asset_direction"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    # Degrees clockwise from true north, and how far off it may be (either way).
    heading: Mapped[float] = mapped_column(Float)
    accuracy: Mapped[float] = mapped_column(Float)
    # Where it comes from (`directions.SOURCES`) and what: "mapillary:123" for a street image.
    source: Mapped[str] = mapped_column(String(16))
    source_ref: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class StreetSourceSetting(Base):
    """A source of street-level images as an account set it up (`steward.street`): switched on
    (= the account agrees that the coordinates of the point it looks at go to the provider) and
    its access token, where the provider needs one."""

    __tablename__ = "street_source_setting"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Encrypted with steward.crypto.SecretBox, like the Immich key.
    api_key_encrypted: Mapped[str | None] = mapped_column(Text)
    # `street.KEY_PROBLEMS`, as the provider answered the last time.
    key_problem: Mapped[str | None] = mapped_column(String(16))


class MapTileUsage(Base):
    """Tiles of a source the browsers of an account loaded, per day (the own count, D-146)."""

    __tablename__ = "map_tile_usage"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    tiles: Mapped[int] = mapped_column(Integer, default=0)


class MapAuto(Base):
    """Which source the map of an account shows far out and close up when switching by itself
    (D-143); whether it switches is kept in the browser."""

    __tablename__ = "map_auto"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    far_source: Mapped[str | None] = mapped_column(String(32))
    near_source: Mapped[str | None] = mapped_column(String(32))
    # The near source shows from this zoom on.
    switch_zoom: Mapped[int] = mapped_column(Integer)


class Job(Base):
    """Background task: run inside the core (steward.jobs.JobRunner) or leased by a worker."""

    __tablename__ = "job"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32))
    # queued | running | done | failed
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    progress: Mapped[dict[str, Any]] = mapped_column(default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    # Higher first. Jobs the user waits for are above background ones.
    priority: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    # Worker jobs: the module to run and the lease of the worker that took the job.
    module_id: Mapped[str | None] = mapped_column(String(32))
    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("worker.id", ondelete="SET NULL")
    )
    lease_until: Mapped[datetime | None]


class ModuleRun(Base):
    """One run of a location module on an asset, and its result."""

    __tablename__ = "module_run"
    __table_args__ = (
        Index("ix_module_run_asset_module", "asset_id", "module_id"),
        # The run of a job: looked up for every job a worker may lease (locked photos wait).
        Index("ix_module_run_job", "job_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("asset.id", ondelete="CASCADE"))
    module_id: Mapped[str] = mapped_column(String(32))
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("job.id", ondelete="SET NULL"))
    # queued | running | done | failed
    status: Mapped[str] = mapped_column(String(16), default="queued")
    # Reported by the module with the result.
    module_version: Mapped[str | None] = mapped_column(String(32))
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), default=list
    )
    error: Mapped[str | None] = mapped_column(Text)
    # Part of the photo the run looked at (FR-35): {"x", "y", "w", "h"} as shares of the width
    # and height of the oriented photo; None (SQL NULL) for the whole photo.
    region: Mapped[dict[str, float] | None] = mapped_column(
        JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")
    )
    # The photo was turned this many degrees clockwise for the run (shown so in the app; the
    # region, if any, is on the turned photo).
    turn: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Why a failed run failed, one of `worker_queue.FAILURE_CODES` (or a newer worker's code);
    # `error` keeps the details.
    error_code: Mapped[str | None] = mapped_column(String(32))
    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("worker.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None]


class AssetOrientation(Base):
    """How a photo looks turned, by the `orientation` module of a worker (D-237): the latest
    answer for its image as Immich shows it. Goes with its run: when the image changes (turned in
    Immich or here), the runs are dropped and this with them."""

    __tablename__ = "asset_orientation"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("module_run.id", ondelete="CASCADE"))
    # The turn the photo has now, in quarter turns counter-clockwise (1: it needs 90 degrees
    # clockwise), and how sure the module is of it; with the chance of each of the four.
    turn: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Float)
    probs: Mapped[list[float]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    module_version: Mapped[str] = mapped_column(String(32))
    # The user said it is right as it is: not offered again (until the image changes).
    kept: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class CameraClock(Base):
    """How far off the clock of a camera is, over a period, as the account set it (D-319): the
    shift added to the time the camera wrote gives the time of the day the photos are laid on
    ("the time of the place"), so that the photos of several cameras line up. A camera is
    `make + CAMERA_SEPARATOR + model`, as the filter "Camera" names it; the period is by the clock
    of the camera, either end open. Periods of one camera do not overlap: a new one cuts the older.

    The clock is of the camera of `owner_id`, whose photos they are: the same model of a partner is
    another camera. A partner's camera takes the periods its owner set, unless the account set its
    own for it, which then win (and are marked where they differ).
    """

    __tablename__ = "camera_clock"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    # Whose photos (and so whose camera): the account itself, or a partner of it.
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    camera: Mapped[str] = mapped_column(String(512))
    # From (included) and to (not included), by the clock of the camera; None: no end.
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    shift_s: Mapped[int] = mapped_column(Integer)
    # How much the clock goes off a day, in seconds: the shift at a time of the period is
    # `shift_s` (at `valid_from`) plus this for each day since; 0 without a start.
    drift_s_per_day: Mapped[float] = mapped_column(Float, default=0.0)
    # The camera whose clock it was lined up with; None: the time of the place itself.
    relative_to: Mapped[str | None] = mapped_column(String(512))
    # manual | carried (the shift of a day next to it) | pairs | clock_photo
    source: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class DetailMatch(Base):
    """How well two photos match point by point: the answer of the `details` module of a worker
    about a photo and a photo another module found for it (D-225). The newest answer replaces
    the older one."""

    __tablename__ = "detail_match"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    other_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # Points paired up between the two photos, and those of them that fit one geometry.
    matches: Mapped[int] = mapped_column(Integer)
    inliers: Mapped[int] = mapped_column(Integer)
    # Some of the fitting pairs for drawing: [x, y, x of the other, y of the other], 0..1 of the
    # sides of the previews.
    lines: Mapped[list[list[float]]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), default=list
    )
    module_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Masks (D-248): points on people, animals or vehicles were left out of either photo (None:
    # no masks were asked for), and with which groups and growth ("off" without masks; None:
    # compared before masks existed). A pair compared with other masks than the account's now
    # is compared again when one of its photos has any of the groups (`steward.masks`).
    masked: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    mask_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class AssetObjects(Base):
    """What is in a photo, by the `objects` module of a worker (D-248): people, animals and
    vehicles with their share of the photo, every object found, and a small label map to show the
    masks. Goes with its run: when the image changes, the runs are dropped and this with them."""

    __tablename__ = "asset_objects"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("module_run.id", ondelete="CASCADE"))
    # {"person": {"count": 2, "cover": 0.31}, ...}: the groups found only.
    groups: Mapped[dict[str, Any]]
    # [{"class": 0, "confidence": 0.9, "box": [x1, y1, x2, y2]}, ...]: the 80 classes of COCO.
    found: Mapped[list[dict[str, Any]]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    # The label map as a PNG (0 nothing, 1 person, 2 animal, 3 vehicle), its long side 96 px.
    labels: Mapped[bytes] = mapped_column(LargeBinary)
    module_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


# Length of the vectors of the similar-photos module (MegaLoc, M3).
EMBEDDING_DIM = 8448


class Embedding(Base):
    """Vector of a photo, or of a part of it, computed by a run of a retrieval module (M3).

    One per asset and module for the whole photo (the newest run replaces the older vector), and
    one for the latest part. The search looks among the `located` rows of the user's own photos.
    """

    __tablename__ = "embedding"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("module_run.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    module_id: Mapped[str] = mapped_column(String(32))
    module_version: Mapped[str] = mapped_column(String(32))
    # Vector of a part of the photo (FR-35): never searched among.
    region: Mapped[bool] = mapped_column(Boolean)
    # Whole photo whose asset has a location: kept in step with the asset by
    # `steward.embeddings.refresh_located`.
    located: Mapped[bool] = mapped_column(Boolean)
    vector: Mapped[Any] = mapped_column(HALFVEC(EMBEDDING_DIM))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class SimilarHint(Base):
    """How similar the most similar photo with a location is, for a photo without one: the
    badge and the filter "similar with a location" of the gallery. Computed in the background
    (`steward.similar_hints`), so the gallery need not search per photo."""

    __tablename__ = "similar_hint"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    similarity: Mapped[float] = mapped_column(Float)
    # Calibrated as the candidates of similar photos are (`modules.similar.calibrated`).
    score: Mapped[float] = mapped_column(Float)
    # The most similar photo; no foreign key: it may go before the next refresh.
    neighbor_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # All the similar photos with a location found, most similar first: the background
    # comparison of details takes them from here instead of searching again (D-268). None in
    # hints from before 0.16.
    neighbor_ids: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(Uuid), nullable=True)
    computed_at: Mapped[datetime] = mapped_column(default=utcnow)


class ViewNeighbor(Base):
    """The photos most similar to a photo among all the photos of the account, with or without a
    location (`steward.view_groups`): the graph the groups are built from. Kept, so that new
    thresholds and new locations need no search."""

    __tablename__ = "view_neighbor"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    # Most similar first; no foreign keys: a neighbor may go before the next refresh.
    neighbor_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid))
    similarities: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    computed_at: Mapped[datetime] = mapped_column(default=utcnow)


class ViewFolder(Base):
    """A folder of groups the user keeps together, shown together (D-201): one place seen from many
    sides, the documents. The groups do not change; a group is in one folder at most."""

    __tablename__ = "view_folder"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class ViewGroup(Base):
    """A group of photos of one view (`steward.view_groups`), on a tab of the page "Groups"."""

    __tablename__ = "view_group"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    # The tab: "environment" (similar surroundings, MegaLoc).
    kind: Mapped[str] = mapped_column(String(16))
    # Given by the user; None: not named.
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Photos of the group tell nothing about the place (a pet, documents): never suggested.
    trash: Mapped[bool] = mapped_column(Boolean, default=False)
    # How close its photos are to each other, as of the last rebuild (`view_groups.closeness`).
    similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Taken apart by the user: its photos, all taken out, link nothing among them. The row stays,
    # or the next rebuild would build the group again, and it can be brought back.
    dissolved: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # The folder the user put it in; kept by the rebuilds, as the name.
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("view_folder.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class ViewPhotoTrash(Base):
    """A photo that shows nothing of the place (a pet, a document): never suggested, and left out
    of the groups, which it links no more."""

    __tablename__ = "view_photo_trash"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    # "user", or "auto": close to several photos the user marked (`view_groups.auto_mark`).
    source: Mapped[str] = mapped_column(String(8), default="user", server_default="user")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ViewPhotoKeep(Base):
    """A photo the user said does show the place, taking its mark back: never marked
    automatically again (until the user marks it by hand)."""

    __tablename__ = "view_photo_keep"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ViewGroupMember(Base):
    """A photo of a group: found by the rule ("core", "attached"), added by the user ("added"), or
    taken out by the user ("excluded": not in the group, and kept out by the rebuilds)."""

    __tablename__ = "view_group_member"
    __table_args__ = (
        # A photo is in one group at most.
        Index(
            "ux_view_group_member_asset",
            "asset_id",
            unique=True,
            postgresql_where=text("role <> 'excluded'"),
        ),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("view_group.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class TimeWrite(Base):
    """A date of a photo Steward wrote in Immich with the shift of its camera clock (D-322, 3b),
    and what was there before, to undo it. The photos written by one click share `batch_id`."""

    __tablename__ = "time_write"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(index=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), index=True
    )
    camera: Mapped[str] = mapped_column(String(512))
    shift_s: Mapped[int] = mapped_column(Integer)
    # The dates sent to Immich: the one written and the one to put back ("2023-04-22T19:34:43.500
    # +02:00"; without an offset for a photo with no zone).
    written: Mapped[str] = mapped_column(String(40))
    before: Mapped[str] = mapped_column(String(40))
    # `dateTimeOriginal` (UTC) Immich had after the write: an undo leaves a date changed since.
    written_taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The photo as Steward knew it before, put back by an undo.
    before_shown: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    before_taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    before_time_zone: Mapped[str | None] = mapped_column(String(64))
    before_clock_zone: Mapped[str | None] = mapped_column(String(16))
    before_shift_s: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    undone_at: Mapped[datetime | None]


class TrackDevice(Base):
    """A thing that recorded GPS tracks of the account: a logger, a watch, a phone (D-329). The
    files of a track seldom name it (`signs`: what the files said of it, so the next file of the
    same goes to it); the user names it, joins two into one. Not shared with partners."""

    __tablename__ = "track_device"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(128))
    # What the files said of where they came from (`steward.track_files`), each once.
    signs: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), default=list
    )
    # Named by the user (or joined): the files said nothing sure of it before.
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class TrackDeviceCamera(Base):
    """A camera of the account that went with a track device on a day (D-329): its photos of
    that day are set by that track first, and the Day shows them with it. Any number of cameras
    to a device on a day, and back; another day, other cameras."""

    __tablename__ = "track_device_camera"

    device_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("track_device.id", ondelete="CASCADE"), primary_key=True
    )
    # As `CameraClock.camera`; the account's own camera.
    camera: Mapped[str] = mapped_column(String(512), primary_key=True)
    # The day as the Day has it: the local date of the photos.
    day: Mapped[date] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class DayWayCamera(Base):
    """A camera of the account that went along the way of another camera on a day (D-336): the
    way of the photos with a location of that camera, the account's own or a partner's. Its
    photos of that day without a location are set on that way; without a link, only on the way
    of their own camera (and on a track joined to it)."""

    __tablename__ = "day_way_camera"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    # The day as the Day has it: the local date of the photos.
    day: Mapped[date] = mapped_column(primary_key=True)
    # Whose camera the way is of (the account or a partner), and the camera, as
    # `CameraClock.camera`.
    way_owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    way_camera: Mapped[str] = mapped_column(String(512), primary_key=True)
    # The account's own camera that went along it.
    camera: Mapped[str] = mapped_column(String(512), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class TrackFile(Base):
    """A file of a track as it was loaded: the points it added to its device go with it."""

    __tablename__ = "track_file"
    __table_args__ = (UniqueConstraint("account_id", "sha256", name="uq_track_file_sha256"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("track_device.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    # gpx | tcx | kml | geojson | google_timeline | google_records | google_semantic
    format: Mapped[str] = mapped_column(String(32))
    # Of the bytes loaded: the same file again is refused.
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    # The points in the file (after thinning), those it added, and those its device had already.
    points: Mapped[int] = mapped_column(Integer)
    added: Mapped[int] = mapped_column(Integer)
    start_at: Mapped[datetime | None]
    end_at: Mapped[datetime | None]
    # The time of its points was shifted by this much (D-334): they are stored shifted.
    shift_s: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class TrackPoint(Base):
    """A point of the way of a track device: one a second at most (the first file wins)."""

    __tablename__ = "track_point"

    device_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("track_device.id", ondelete="CASCADE"), primary_key=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    altitude: Mapped[float | None] = mapped_column(REAL)
    # How far off it may be, in metres, as the file said (hdop is turned into metres).
    accuracy: Mapped[float | None] = mapped_column(REAL)
    # The offset of the local time from UTC the file gave with the time (Google Timeline), minutes.
    utc_offset_min: Mapped[int | None] = mapped_column(Integer)
    file_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("track_file.id", ondelete="CASCADE"), index=True
    )


class PlaceCheckOk(Base):
    """The user's word that a photo a check asked about (`steward.place_checks`, D-361) is right
    where it is: not asked about again by that check while it stays there."""

    __tablename__ = "place_check_ok"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    # The check asked.
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    # Where it was then.
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
