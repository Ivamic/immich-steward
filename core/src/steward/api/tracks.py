# SPDX-License-Identifier: AGPL-3.0-or-later
"""The GPS tracks of the account (`steward.tracks`, D-329): their devices, files and cameras."""

from datetime import date, datetime, time, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field

from steward import day as day_module
from steward import tracks
from steward.deps import CurrentAccount, DbDep
from steward.errors import ApiError
from steward.gallery import camera_options
from steward.track_files import MOST_BYTES, TrackFileError

router = APIRouter(prefix="/tracks")


class TrackFileOut(BaseModel):
    id: UUID
    name: str
    format: str
    points: int
    # Of them, those it added (the rest its device had at the same second).
    added: int
    start_at: datetime | None
    end_at: datetime | None
    created_at: datetime
    # The shift of the time of its points (D-334).
    shift_s: int
    # The local dates of its points, as the Day has them.
    first_day: date | None
    last_day: date | None
    days: int


class TrackDeviceOut(BaseModel):
    id: UUID
    name: str
    # Named by the user: a device made for a file is not, until then.
    confirmed: bool
    # The cameras of the account that went with it, on any of its days.
    cameras: list[str]
    points: int
    start_at: datetime | None
    end_at: datetime | None
    files: list[TrackFileOut]


class CameraOut(BaseModel):
    value: str
    make: str
    model: str
    count: int


class TracksOut(BaseModel):
    devices: list[TrackDeviceOut]
    # The cameras of the account, to join to a device.
    cameras: list[CameraOut]


@router.get("")
async def get_tracks(account: CurrentAccount, db: DbDep) -> TracksOut:
    found = await tracks.devices(db, account.id)
    return TracksOut(
        devices=[
            TrackDeviceOut(
                **{k: v for k, v in d.__dict__.items() if k != "files"},
                files=[TrackFileOut(**f.__dict__) for f in d.files],
            )
            for d in found
        ],
        cameras=[CameraOut(**c) for c in await camera_options(db, account)],
    )


class LoadedOut(BaseModel):
    name: str
    format: str
    # added | same_file (loaded before) | nothing_new (every point was there already)
    status: str
    points: int
    added: int
    start_at: datetime | None
    end_at: datetime | None
    file_id: UUID | None
    device_id: UUID | None
    device_name: str | None
    # Made for this file: to name, or to join to another device.
    device_new: bool
    same_as: str | None


class LoadOut(BaseModel):
    files: list[LoadedOut]


@router.post("/files")
async def load_file(
    request: Request,
    account: CurrentAccount,
    db: DbDep,
    name: Annotated[str, Query(min_length=1, max_length=255)],
    device_id: UUID | None = None,
    device_name: Annotated[str | None, Query(max_length=128)] = None,
) -> LoadOut:
    """A file of a track (or a ZIP of them) as the body of the request: into the device given,
    a new one named `device_name`, or else the one it is of by what it says (a new one when
    none is). Read here: nothing of it leaves the core."""
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MOST_BYTES:
            raise ApiError(413, "track_file_too_big", most_mb=MOST_BYTES // (1024 * 1024))
    if not data:
        raise ApiError(422, "track_file_empty")
    try:
        loaded = await tracks.load_file(
            db, account.id, name, bytes(data), device_id, (device_name or "").strip() or None
        )
    except TrackFileError as error:
        raise ApiError(422, error.code, name=name) from error
    return LoadOut(files=[LoadedOut(**one.__dict__) for one in loaded])


class DeviceIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)


@router.patch("/devices/{device_id}", status_code=204)
async def change_device(
    device_id: UUID, body: DeviceIn, account: CurrentAccount, db: DbDep
) -> None:
    await tracks.change(db, account.id, device_id, body.name)


class JoinIn(BaseModel):
    into_id: UUID


@router.post("/devices/{device_id}/join", status_code=204)
async def join_device(device_id: UUID, body: JoinIn, account: CurrentAccount, db: DbDep) -> None:
    """The device becomes one with `into_id` (its points, files and cameras go there)."""
    await tracks.join(db, account.id, device_id, body.into_id)


@router.delete("/devices/{device_id}", status_code=204)
async def delete_device(device_id: UUID, account: CurrentAccount, db: DbDep) -> Response:
    await tracks.delete_device(db, account.id, device_id)
    return Response(status_code=204)


class DayCameraOut(BaseModel):
    camera: str
    photos: int


class TrackDayOut(BaseModel):
    day: date
    points: int
    start_at: datetime
    end_at: datetime
    # The account's own photos the Day lays on it, and of them those to place.
    photos: int
    unlocated: int
    # The cameras that went with the device that day.
    cameras: list[str]
    # The account's cameras with photos laid on the day, and how many: the most first.
    shot: list[DayCameraOut]


class TrackDaysOut(BaseModel):
    days: list[TrackDayOut]


@router.get("/devices/{device_id}/days")
async def get_days(device_id: UUID, account: CurrentAccount, db: DbDep) -> TrackDaysOut:
    """The days the device has points on, the newest first, with the photos of each."""
    found = await tracks.days(db, account.id, device_id)
    if not found:
        return TrackDaysOut(days=[])
    by_camera: dict[date, dict[str, int]] = {}
    counted = await day_module.laid_days(
        db,
        account.id,
        datetime.combine(found[-1].day, time()),
        datetime.combine(found[0].day + timedelta(days=1), time()),
        by_camera,
    )
    return TrackDaysOut(
        days=[
            TrackDayOut(
                day=d.day,
                points=d.points,
                start_at=d.start_at,
                end_at=d.end_at,
                photos=counted[d.day][0] if d.day in counted else 0,
                unlocated=counted[d.day][1] if d.day in counted else 0,
                cameras=d.cameras,
                shot=[
                    DayCameraOut(camera=camera, photos=n)
                    for camera, n in sorted(
                        by_camera.get(d.day, {}).items(), key=lambda cn: (-cn[1], cn[0])
                    )
                ],
            )
            for d in found
        ]
    )


class CameraIn(BaseModel):
    camera: str = Field(max_length=512)
    # The day it went with the device (local date, as the Day has it).
    day: date


@router.post("/devices/{device_id}/cameras", status_code=204)
async def link_camera(device_id: UUID, body: CameraIn, account: CurrentAccount, db: DbDep) -> None:
    await tracks.link_camera(db, account.id, device_id, body.camera, body.day)


@router.delete("/devices/{device_id}/cameras", status_code=204)
async def unlink_camera(
    device_id: UUID,
    account: CurrentAccount,
    db: DbDep,
    camera: Annotated[str, Query(max_length=512)],
    day: date,
) -> Response:
    await tracks.unlink_camera(db, account.id, device_id, camera, day)
    return Response(status_code=204)


class MoveIn(BaseModel):
    # To a device of the account, or a new one of this name.
    device_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=128)


class MovedOut(BaseModel):
    device_id: UUID


@router.post("/files/{file_id}/move")
async def move_file(file_id: UUID, body: MoveIn, account: CurrentAccount, db: DbDep) -> MovedOut:
    """A file goes to another device with its points (a device left without files goes)."""
    if body.device_id is None and body.name is None:
        raise ApiError(422, "invalid_request")
    return MovedOut(
        device_id=await tracks.move_file(db, account.id, file_id, body.device_id, body.name)
    )


class ShiftIn(BaseModel):
    # From the time the file came with.
    shift_s: int


class ShiftedOut(BaseModel):
    # The points the file has now (one landing on a second another file had is dropped).
    added: int


@router.put("/files/{file_id}/shift")
async def shift_file(
    file_id: UUID, body: ShiftIn, account: CurrentAccount, db: DbDep
) -> ShiftedOut:
    """The time of a file's points shifted, as the clock of a camera (D-334)."""
    return ShiftedOut(added=await tracks.shift_file(db, account.id, file_id, body.shift_s))


@router.delete("/files/{file_id}", status_code=204)
async def delete_file(file_id: UUID, account: CurrentAccount, db: DbDep) -> Response:
    await tracks.delete_file(db, account.id, file_id)
    return Response(status_code=204)
