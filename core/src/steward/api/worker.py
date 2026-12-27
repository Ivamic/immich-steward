# SPDX-License-Identifier: AGPL-3.0-or-later
"""API for workers: processes that run ML modules, here or on another machine (NFR-04).

A worker authenticates with the shared token (`STEWARD_WORKER_TOKEN`), registers, then pulls jobs:
it never needs incoming connections and never sees an Immich API key. The image of a job comes
from the core, which fetches it from Immich with the key of the photo's owner.
"""

import asyncio
import base64
import binascii
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from steward import (
    __version__,
    account_settings,
    embeddings,
    locked,
    masks,
    partners,
    street,
    worker_queue,
    worker_refusals,
)
from steward.deps import DbDep, SecretBoxDep, SettingsDep
from steward.errors import ApiError
from steward.finite import is_finite
from steward.images import MAX_SIDE, UnreadableImage, crop, turned
from steward.immich import ImmichError
from steward.immich.client import (
    ImmichAuthError,
    ImmichPermissionError,
    ImmichUnreachableError,
)
from steward.immich.thumbnails import ThumbnailFetcher
from steward.models import Account, Asset, Worker
from steward.modules import REMOTE_MODULES

router = APIRouter(prefix="/worker")

# Version of this API. Within a major version of the app it only grows by additions both sides
# can do without, so the core takes workers of any protocol from MIN_WORKER_PROTOCOL on, newer
# ones too; the worker in turn checks the core's protocol against its own minimum. Raise the
# minimum only in a new major version.
PROTOCOL_VERSION = 1
MIN_WORKER_PROTOCOL = 1
# The version of the last release whose worker changed: an older worker is asked to update, in its
# log and on the Status page. Raise it only when the worker changed (release checklist), not
# with every release of the app: workers of the same major version keep working (the protocol).
RECOMMENDED_WORKER_VERSION = "0.21.0rc1"
# Workers may send at most this many candidates per run.
MAX_CANDIDATES = 50
# The longest vector pgvector stores as halfvec.
MAX_EMBEDDING_DIM = 16_000


def check_token(
    settings: SettingsDep, authorization: Annotated[str | None, Header()] = None
) -> None:
    if settings.worker_token is None or not settings.worker_token.get_secret_value():
        raise ApiError(503, "workers_disabled")
    expected = f"Bearer {settings.worker_token.get_secret_value()}"
    if authorization is None or not secrets.compare_digest(authorization, expected):
        raise ApiError(401, "worker_unauthorized")


async def current_worker(
    db: DbDep,
    _: Annotated[None, Depends(check_token)],
    x_worker_id: Annotated[UUID | None, Header()] = None,
) -> Worker:
    worker = await db.get(Worker, x_worker_id) if x_worker_id else None
    if worker is None:
        # E.g. the core database was reset: the worker registers again.
        raise ApiError(401, "worker_unknown")
    return worker


WorkerDep = Annotated[Worker, Depends(current_worker)]


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    modules: list[str] = Field(max_length=50)
    device: str = Field(default="cpu", max_length=100)
    version: str = Field(max_length=32)
    protocol_version: int
    # The oldest core protocol the worker works with; workers before 0.6.0 send none.
    min_core_protocol: int = 1
    # New at every start of the worker; workers before 0.2.3 send none.
    instance_id: UUID | None = None


class RegisterResponse(BaseModel):
    worker_id: UUID
    lease_seconds: int
    protocol_version: int = PROTOCOL_VERSION
    # Lets the worker say in its log that it should be updated (0.7.0): when it is older than
    # the recommended version; the core's version is the one to install.
    core_version: str = __version__
    worker_recommended: str = RECOMMENDED_WORKER_VERSION


class LeaseRequest(BaseModel):
    modules: list[str] = Field(min_length=1, max_length=50)


class LeasedJob(BaseModel):
    job_id: UUID
    module: str
    asset_id: UUID
    attempt: int
    lease_seconds: int
    # Jobs of pair modules: what to compare the job's photo with, photos of the library
    # (`details`) or street-level images, "mapillary:123" (`street`). The worker asks for each
    # with `image?other=`.
    others: list[str] = Field(default_factory=list)
    # `details` (D-248): what to leave out of both photos, {"groups": [...], "grow": pixels}.
    masks: dict[str, Any] | None = None
    # `details` (D-266): a fingerprint of each photo to compare with, which changes when its
    # preview does; a worker that fetched the photo before need not fetch it again. None for a
    # photo of the locked folder, which is fetched every time and never kept (D-262).
    fingerprints: dict[str, str] = Field(default_factory=dict)


def fingerprint(asset: Asset) -> str:
    """Of the preview Immich gives of the photo (`_other_image`): another one after an edit."""
    text = f"{asset.immich_id}|{asset.immich_updated_at.isoformat()}|{asset.is_edited}|preview"
    return hashlib.sha256(text.encode()).hexdigest()[:32]


async def _fingerprints(db: AsyncSession, others: list[str]) -> dict[str, str]:
    ids = [UUID(other) for other in others]
    assets = await db.scalars(select(Asset).where(Asset.id.in_(ids), Asset.visibility != "locked"))
    return {str(asset.id): fingerprint(asset) for asset in assets}


class ResultPart(BaseModel):
    """A part of what a module found: a model that broke down (half precision on some GPUs)
    gives NaN or infinity, which no result may have."""

    model_config = ConfigDict(allow_inf_nan=False)


class CandidateIn(ResultPart):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    score: float = Field(ge=0, le=1)
    radius_m: float | None = Field(default=None, ge=0)
    kind: str = Field(default="point", max_length=32)
    evidence: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evidence")
    @classmethod
    def _finite(cls, value: dict[str, Any]) -> dict[str, Any]:
        # `allow_inf_nan` does not look into values of any type.
        if not is_finite(value):
            raise ValueError("NaN or infinity")
        return value


class EmbeddingIn(BaseModel):
    dim: int = Field(ge=1, le=MAX_EMBEDDING_DIM)
    # Base64 of `dim` little-endian float16 numbers.
    data: str = Field(max_length=(MAX_EMBEDDING_DIM * 2 + 2) // 3 * 4)


class PairIn(ResultPart):
    other: str = Field(max_length=100)
    matches: int = Field(ge=0, le=100_000)
    inliers: int = Field(ge=0, le=100_000)
    # x, y in the job's photo and x, y in the other, 0..1 of the sides.
    lines: list[tuple[float, float, float, float]] = Field(default_factory=list, max_length=200)
    # `street` only: how alike (MegaLoc), whether matched point by point, the view of a
    # panorama, and the degrees the photo looks to the right of the image (with their spread).
    similarity: float | None = Field(default=None, ge=-1, le=1)
    checked: bool = False
    view: int | None = Field(default=None, ge=0, le=64)
    offset: float | None = Field(default=None, ge=-180, le=180)
    spread: float | None = Field(default=None, ge=0, le=180)
    # The width of view of the photo the offset was worked out with (found from the points).
    fov: float | None = Field(default=None, ge=1, le=180)
    # `details` with masks (D-248): points on the groups were left out of either photo.
    masked: bool | None = None


class OrientationIn(ResultPart):
    # The chance of each turn the photo has now: 0, 90 degrees counter-clockwise, 180, 90 clockwise.
    probs: list[float] = Field(min_length=4, max_length=4)
    # How many turns of the photo the module looked at.
    looks: int = Field(default=1, ge=1, le=4)


class ObjectGroupIn(ResultPart):
    count: int = Field(ge=0, le=300)
    cover: float = Field(ge=0, le=1)


class FoundIn(ResultPart):
    class_: int = Field(alias="class", ge=0, le=79)
    confidence: float = Field(ge=0, le=1)
    box: list[float] = Field(min_length=4, max_length=4)


class ObjectsIn(BaseModel):
    """What is in the photo (the `objects` module, D-248)."""

    groups: dict[Literal["person", "animal", "vehicle"], ObjectGroupIn]
    found: list[FoundIn] = Field(max_length=300)
    # Base64 of the label map, a PNG (a few hundred bytes; at most 64 KB).
    labels: str = Field(max_length=90_000)


class ResultRequest(BaseModel):
    module_version: str = Field(min_length=1, max_length=32)
    candidates: list[CandidateIn] = Field(max_length=MAX_CANDIDATES)
    # From retrieval modules (M3) instead of candidates.
    embedding: EmbeddingIn | None = None
    # From pair modules instead of candidates: as many as a job of either names.
    pairs: list[PairIn] | None = Field(
        default=None, max_length=max(worker_queue.MAX_OTHERS, worker_queue.STREET_OTHERS)
    )
    # From the `orientation` module instead of candidates.
    orientation: OrientationIn | None = None
    # From the `objects` module instead of candidates.
    objects: ObjectsIn | None = None


class FailRequest(BaseModel):
    error: str = Field(max_length=2000)
    # False when running again cannot help (e.g. the image cannot be decoded).
    retry: bool = True
    # Why it failed (`worker_queue.FAILURE_CODES`); workers before 0.2.3 send none.
    code: str | None = Field(default=None, pattern=r"^[a-z_]{1,32}$")


@router.post("/register", dependencies=[Depends(check_token)])
async def register(
    body: RegisterRequest, request: Request, db: DbDep, settings: SettingsDep
) -> RegisterResponse:
    refusals: worker_refusals.WorkerRefusals = request.app.state.worker_refusals
    reason = (
        worker_refusals.WORKER_TOO_OLD
        if body.protocol_version < MIN_WORKER_PROTOCOL
        else worker_refusals.CORE_TOO_OLD
        if body.min_core_protocol > PROTOCOL_VERSION
        else None
    )
    if reason:
        refusals.note(body.name, body.version, reason)
        raise ApiError(409, reason, core_version=__version__)
    refusals.forget(body.name)
    worker = await worker_queue.register(
        db,
        body.name,
        body.modules,
        body.device,
        body.version,
        body.instance_id,
        timedelta(minutes=settings.worker_active_minutes),
    )
    return RegisterResponse(worker_id=worker.id, lease_seconds=settings.worker_lease_seconds)


@router.post("/bye", status_code=204)
async def bye(worker: WorkerDep, db: DbDep) -> None:
    """The worker stops; a job it was running goes back to the queue right away."""
    await worker_queue.say_goodbye(db, worker)


class CacheSummary(BaseModel):
    """The state of the worker's cache (D-264), shown on the Status page. Sizes in MB."""

    memory_mb: int = Field(ge=0)
    memory_limit_mb: int = Field(ge=0)
    disk_mb: int = Field(ge=0)
    disk_limit_mb: int = Field(ge=0)
    # As set for the worker: the disk gets less while free space is short.
    disk_asked_mb: int = Field(ge=0)
    # The disk turned out full: memory only until the worker starts again.
    disk_full: bool = False
    # Looked up in the cache, and found there: in the last hour, since the start (and of these,
    # read from the disk).
    asked_hour: int = Field(ge=0)
    found_hour: int = Field(ge=0)
    asked: int = Field(ge=0)
    found: int = Field(ge=0)
    from_disk: int = Field(ge=0)


class StateRequest(BaseModel):
    state: Literal["idle", "busy", "downloading", "loading", "working"]
    module: str | None = Field(default=None, max_length=32)
    # Workers from 0.16 send it once a minute at most, when it changed.
    cache: CacheSummary | None = None


@router.post("/state", status_code=204)
async def state(body: StateRequest, worker: WorkerDep, db: DbDep) -> None:
    """What the worker is doing now, for the people waiting for it (older workers never say),
    and the state of its cache."""
    if body.cache is not None:
        worker.cache = body.cache.model_dump() | {"at": datetime.now(UTC).isoformat()}
    await worker_queue.set_state(db, worker, body.state, body.module)


@router.post("/lease", response_model=None)
async def lease(
    body: LeaseRequest, worker: WorkerDep, db: DbDep, settings: SettingsDep
) -> LeasedJob | Response:
    """The next job for the worker's modules, or 204 when there is nothing to do."""
    modules = body.modules
    # A worker before 0.15 cannot mask: while masks are on, it compares no details (D-256).
    masked = masks.DETAILS in modules and await masks.any_on(db)
    if masked and not masks.masking_worker(worker):
        modules = [m for m in modules if m != masks.DETAILS]

    def able(other: Worker, module: str) -> bool:
        return module != masks.DETAILS or not masked or masks.masking_worker(other)

    gpu_elsewhere = await worker_queue.taken_by_gpu(
        db, worker, timedelta(minutes=settings.worker_active_minutes), able
    )
    leased = await worker_queue.lease(
        db, worker, modules, settings.worker_lease_seconds, gpu_elsewhere
    )
    if leased is None:
        return Response(status_code=204)
    assert leased.job.module_id is not None
    others = worker_queue.others_of(leased.job)
    details_job = leased.job.module_id == masks.DETAILS
    mask = None
    if leased.job.module_id == masks.DETAILS and leased.job.account_id is not None:
        personal = await account_settings.get_all(db, leased.job.account_id)
        mask = masks.param_of(personal)
        # The answers keep with which masks they were made.
        leased.job.payload = {**leased.job.payload, "mask_key": masks.key_of(personal)}
        await db.commit()
    return LeasedJob(
        job_id=leased.job.id,
        module=leased.job.module_id,
        asset_id=leased.run.asset_id,
        attempt=leased.job.attempts,
        lease_seconds=settings.worker_lease_seconds,
        others=others,
        masks=mask,
        fingerprints=await _fingerprints(db, others) if others and details_job else {},
    )


@router.post("/jobs/{job_id}/heartbeat", status_code=204)
async def heartbeat(job_id: UUID, worker: WorkerDep, db: DbDep, settings: SettingsDep) -> None:
    leased = await worker_queue.leased_job(db, worker, job_id)
    await worker_queue.heartbeat(db, leased, settings.worker_lease_seconds)


@router.get("/jobs/{job_id}/image")
async def image(
    job_id: UUID,
    request: Request,
    worker: WorkerDep,
    db: DbDep,
    box: SecretBoxDep,
    other: str | None = Query(default=None, max_length=100),
) -> Response:
    """The preview of the job's photo (JPEG or WebP, about 1440 px on the long side).

    With `other`: the preview of one of the photos the job compares its photo with, as Immich
    shows it. When it is not one of them or cannot be had (gone, in the closed locked folder),
    the answer is 404 `other_unavailable` and the worker goes on without it.

    For a run on a part of the photo, the part is cut from the full-size image (the preview
    when the API key may not download originals, and for videos), as a JPEG of up to 1440 px.
    For a run on a photo the user turned, the photo (or the part, cut after turning) is turned
    the same way.

    When the photo cannot be had, the core records why itself and answers 410
    `image_unavailable`: the worker drops the job. When Immich does not answer at all, the job
    goes back to the queue without using up an attempt, and the answer is 503
    `immich_unreachable`: the worker waits a little.
    """
    leased = await worker_queue.leased_job(db, worker, job_id)
    if other is not None and leased.job.module_id == worker_queue.STREET_MODULE:
        return await _street_image(request, db, box, leased, other)
    if other is not None:
        try:
            other_id = UUID(other)
        except ValueError:
            raise ApiError(404, "other_unavailable") from None
        return await _other_image(request, db, box, worker, leased, other_id)
    await db.commit()  # releases the row lock while Immich is asked
    asset = await db.get(Asset, leased.run.asset_id)
    account = await db.get(Account, asset.account_id) if asset else None
    if asset is None or account is None:
        await _image_failed(db, worker, job_id, "photo not found", worker_queue.IMAGE_UNAVAILABLE)
    assert asset is not None and account is not None
    fetcher: ThumbnailFetcher = request.app.state.thumbnails
    region, turn = leased.run.region, leased.run.turn
    try:
        session = await locked.image_session(db, box, asset)
    except ApiError:
        # The folder closed after the job was handed out: it waits for the next opening.
        leased = await worker_queue.leased_job(db, worker, job_id)
        await worker_queue.give_back(db, leased, "the locked folder is closed")
        raise ApiError(503, "locked_closed") from None
    try:
        found = await fetcher.fetch(
            box.decrypt(account.api_key_encrypted),
            asset.immich_id,
            # A video has no full-size image: its part is cut from the frame of the preview.
            "fullsize" if region and asset.type == "IMAGE" else "preview",
            # As Immich shows it: rotated or cropped there, the modules see it so too.
            asset.is_edited,
            session_token=session,
        )
    except ImmichUnreachableError as exc:
        leased = await worker_queue.leased_job(db, worker, job_id)
        await worker_queue.give_back(db, leased, str(exc))
        raise ApiError(503, "immich_unreachable") from exc
    except (ImmichAuthError, ImmichPermissionError) as exc:
        await _image_failed(db, worker, job_id, str(exc), worker_queue.IMMICH_AUTH)
    except ImmichError as exc:
        # 4xx: the photo is gone or Immich cannot make its preview, a retry cannot help;
        # 5xx or no answer in time: Immich may manage next time.
        retry = exc.status is None or exc.status >= 500
        await _image_failed(db, worker, job_id, str(exc), worker_queue.IMAGE_UNAVAILABLE, retry)
    if region or turn:
        try:
            if region:
                shown = await asyncio.to_thread(crop, found.content, region, turn)
            else:
                shown = await asyncio.to_thread(turned, found.content, turn, MAX_SIDE)
        except UnreadableImage as exc:
            await _image_failed(db, worker, job_id, str(exc), worker_queue.IMAGE_INVALID)
        return Response(content=shown, media_type="image/jpeg", headers=_keep(asset))
    return Response(content=found.content, media_type=found.media_type, headers=_keep(asset))


def _keep(asset: Asset) -> dict[str, str]:
    """A photo of the locked folder: the worker keeps nothing of it on its disk (D-262)."""
    return {"Cache-Control": "no-store"} if asset.visibility == "locked" else {}


async def _other_image(
    request: Request,
    db: DbDep,
    box: SecretBoxDep,
    worker: Worker,
    leased: worker_queue.Lease,
    other: UUID,
) -> Response:
    job_id, account_id = leased.job.id, leased.job.account_id
    named = str(other) in worker_queue.others_of(leased.job)
    await db.commit()  # releases the row lock while Immich is asked
    asset = await db.get(Asset, other) if named else None
    account = await db.get(Account, account_id) if account_id else None
    # A partner's photo too (D-269): read with the account's own key, which Immich lets see what
    # partners share, the same check as its thumbnail in the app.
    if asset is None or account is None or not await partners.may_read(db, account.id, asset):
        raise ApiError(404, "other_unavailable")
    try:
        session = await locked.image_session(db, box, asset)
    except ApiError:
        raise ApiError(404, "other_unavailable") from None
    fetcher: ThumbnailFetcher = request.app.state.thumbnails
    try:
        found = await fetcher.fetch(
            box.decrypt(account.api_key_encrypted),
            asset.immich_id,
            "preview",
            asset.is_edited,
            session_token=session,
        )
    except ImmichUnreachableError as exc:
        leased = await worker_queue.leased_job(db, worker, job_id)
        await worker_queue.give_back(db, leased, str(exc))
        raise ApiError(503, "immich_unreachable") from exc
    except ImmichError as exc:
        raise ApiError(404, "other_unavailable") from exc
    return Response(content=found.content, media_type=found.media_type, headers=_keep(asset))


async def _street_image(
    request: Request, db: DbDep, box: SecretBoxDep, leased: worker_queue.Lease, other: str
) -> Response:
    """A street-level image the job compares the photo with, from its provider through the
    core: only one the job names, of a source the account has switched on."""
    account_id = leased.job.account_id
    named = other in worker_queue.others_of(leased.job)
    await db.commit()  # releases the row lock while the provider is asked
    source_id, _, image_id = other.partition(":")
    if not named or account_id is None or not image_id:
        raise ApiError(404, "other_unavailable")
    try:
        content, kind = await street.image(
            db,
            box,
            account_id,
            request.app.state.street_links,
            source_id,
            image_id,
            "large",
            request.app.state.map_transport,
        )
    except ApiError as exc:
        raise ApiError(404, "other_unavailable") from exc
    return Response(content=content, media_type=kind)


async def _image_failed(
    db: DbDep, worker: Worker, job_id: UUID, error: str, code: str, retry: bool = False
) -> NoReturn:
    leased = await worker_queue.leased_job(db, worker, job_id)
    await worker_queue.fail(db, leased, error, retry, code)
    raise ApiError(410, "image_unavailable", reason=code)


@router.post("/jobs/{job_id}/result", status_code=204)
async def result(job_id: UUID, body: ResultRequest, worker: WorkerDep, db: DbDep) -> None:
    leased = await worker_queue.leased_job(db, worker, job_id)
    if leased.job.module_id in worker_queue.PAIR_MODULES:
        pairs = [pair.model_dump() for pair in body.pairs or []]
        await worker_queue.complete_pairs(db, leased, body.module_version, pairs)
        return
    candidates = [c.model_dump() for c in body.candidates]
    remote = REMOTE_MODULES.get(leased.job.module_id or "")
    expected = remote.embedding_dim if remote else None
    vector = None
    if body.embedding is not None or expected is not None:
        if body.embedding is None or body.embedding.dim != expected:
            raise ApiError(422, "embedding_invalid", expected=expected)
        try:
            vector = embeddings.decode(body.embedding.data, body.embedding.dim)
        except embeddings.InvalidEmbedding as exc:
            raise ApiError(422, "embedding_invalid", expected=expected) from exc
    orientation = None
    if leased.job.module_id == "orientation":
        probs = body.orientation.probs if body.orientation else None
        if probs is None or not all(0 <= p <= 1 for p in probs):
            raise ApiError(422, "orientation_invalid")
        orientation = probs
    objects = None
    if leased.job.module_id == "objects":
        if body.objects is None:
            raise ApiError(422, "objects_invalid")
        try:
            labels = base64.b64decode(body.objects.labels, validate=True)
        except binascii.Error as exc:
            raise ApiError(422, "objects_invalid") from exc
        objects = {
            "groups": {g: v.model_dump() for g, v in body.objects.groups.items()},
            "found": [f.model_dump(by_alias=True) for f in body.objects.found],
            "labels": labels,
        }
    await worker_queue.complete(
        db,
        leased,
        body.module_version,
        candidates,
        vector,
        orientation=orientation,
        objects=objects,
    )


@router.post("/jobs/{job_id}/fail", status_code=204)
async def fail(job_id: UUID, body: FailRequest, worker: WorkerDep, db: DbDep) -> None:
    leased = await worker_queue.leased_job(db, worker, job_id)
    code = body.code or (worker_queue.MODULE_ERROR if body.retry else worker_queue.IMAGE_INVALID)
    await worker_queue.fail(db, leased, body.error, body.retry, code)
