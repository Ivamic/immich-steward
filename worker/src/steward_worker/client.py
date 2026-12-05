# SPDX-License-Identifier: AGPL-3.0-or-later
"""HTTP client of the worker API of the core (`/api/worker/...`)."""

import base64
from dataclasses import asdict, dataclass, field
from types import TracebackType
from typing import Any, Self
from uuid import UUID, uuid4

import httpx2

from steward_worker.modules import Candidate, Embedding, Objects, Orientation, PairMatch

# Version of the worker API this worker speaks, and the oldest one of the core it works with.
# Within a major version of the app the protocol only grows by additions both sides can do
# without; raise the minimum only in a new major version.
PROTOCOL_VERSION = 1
MIN_CORE_PROTOCOL = 1
TIMEOUT_S = 60.0


class CoreError(Exception):
    """The core could not be reached or answered with an unexpected error."""


class WorkerUnknown(CoreError):
    """The core does not know this worker (e.g. its database was reset): register again."""


class CoreRefused(CoreError):
    """The core answered a request with an error (it was reached, unlike a plain CoreError)."""

    # HTTP status of the answer, when known.
    status: int | None = None


class LeaseLost(CoreRefused):
    """The job is no longer ours: its lease ran out and another worker may have it."""


class ImageUnavailable(CoreRefused):
    """The core cannot give the photo of the job; it has recorded why, the job is done with."""


class ImmichUnreachable(CoreRefused):
    """Immich does not answer the core; the job went back to the queue."""


class NameTaken(CoreRefused):
    """Another running worker uses the same name."""


class NotSteward(CoreRefused):
    """Something else answers at the core address (e.g. Immich itself): it has no worker API."""


class WorkerTooOld(CoreRefused):
    """The core no longer speaks the protocol of this worker: the worker needs an update."""


class OtherUnavailable(CoreRefused):
    """A photo to compare with cannot be had (gone, or in the locked folder): it is skipped."""


class CoreTooOld(CoreRefused):
    """The core is older than this worker needs: the server needs an update."""


@dataclass(frozen=True)
class LeasedJob:
    job_id: UUID
    module: str
    asset_id: UUID
    attempt: int
    lease_seconds: int
    # Photos to compare the job's photo with (jobs of pair modules): the core's names for them.
    others: tuple[str, ...] = ()
    # `details` (D-248): what to leave out of both photos, {"groups": [...], "grow": pixels};
    # None: nothing (cores before 0.15 never say).
    masks: dict[str, Any] | None = None
    # `details` (D-266): fingerprints of the photos to compare with, by their names, which change
    # when the photo does; none for a photo of the locked folder (cores before 0.16 send none).
    fingerprints: dict[str, str] = field(default_factory=dict)


class CoreClient:
    def __init__(
        self,
        core_url: str,
        token: str,
        transport: httpx2.AsyncBaseTransport | None = None,
        instance_id: UUID | None = None,
    ) -> None:
        self.core_url = core_url.rstrip("/")
        self._http = httpx2.AsyncClient(
            base_url=self.core_url + "/api/worker",
            headers={"Authorization": f"Bearer {token}"},
            timeout=TIMEOUT_S,
            transport=transport,
        )
        self.worker_id: UUID | None = None
        self.lease_seconds = 300
        self.core_version: str | None = None
        self.worker_recommended: str | None = None
        # Tells this worker from another computer that uses the same worker name; kept across
        # restarts when given (`instance_id.load_instance_id`).
        self.instance_id = instance_id or uuid4()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._http.aclose()

    async def register(self, name: str, modules: list[str], device: str, version: str) -> None:
        body = {
            "name": name,
            "modules": modules,
            "device": device,
            "version": version,
            "protocol_version": PROTOCOL_VERSION,
            "min_core_protocol": MIN_CORE_PROTOCOL,
            "instance_id": str(self.instance_id),
        }
        data = (await self._call("POST", "/register", json=body)).json()
        # Cores before 0.6.0 do not say their protocol and take only workers of their own.
        if int(data.get("protocol_version", 1)) < MIN_CORE_PROTOCOL:
            raise CoreTooOld("core_too_old")
        self.worker_id = UUID(data["worker_id"])
        self.lease_seconds = int(data["lease_seconds"])
        # Cores before 0.6.1 do not say their version.
        self.core_version = data.get("core_version")
        # Cores before 0.7.0 do not say which worker they recommend.
        self.worker_recommended = data.get("worker_recommended")

    async def lease(self, modules: list[str]) -> LeasedJob | None:
        response = await self._call("POST", "/lease", json={"modules": modules})
        if response.status_code == 204:
            return None
        data = response.json()
        return LeasedJob(
            job_id=UUID(data["job_id"]),
            module=data["module"],
            asset_id=UUID(data["asset_id"]),
            attempt=int(data["attempt"]),
            lease_seconds=int(data["lease_seconds"]),
            others=tuple(str(other) for other in data.get("others") or ()),
            masks=data.get("masks") or None,
            fingerprints={
                str(other): str(mark) for other, mark in (data.get("fingerprints") or {}).items()
            },
        )

    async def image(self, job_id: UUID, other: str | None = None) -> bytes:
        """The photo of the job, or one of the photos it is compared with."""
        return (await self.image_kept(job_id, other))[0]

    async def image_kept(self, job_id: UUID, other: str | None = None) -> tuple[bytes, bool]:
        """The image as `image`, and whether anything of it may be kept on the disk: not for a
        photo of the locked folder, which the core sends with `Cache-Control: no-store` (D-262)."""
        params = {"other": other} if other else None
        response = await self._call("GET", f"/jobs/{job_id}/image", params=params)
        control = response.headers.get("cache-control", "").lower()
        return response.content, "no-store" not in control

    async def heartbeat(self, job_id: UUID) -> None:
        await self._call("POST", f"/jobs/{job_id}/heartbeat")

    async def result(
        self,
        job_id: UUID,
        version: str,
        output: list[Candidate] | Embedding | Orientation | Objects | dict[str, PairMatch],
    ) -> None:
        body: dict[str, Any] = {"module_version": version, "candidates": []}
        if isinstance(output, Objects):
            body["objects"] = {
                "groups": output.groups,
                "found": output.found,
                "labels": base64.b64encode(output.labels).decode("ascii"),
            }
        elif isinstance(output, Orientation):
            body["orientation"] = {"probs": list(output.probs), "looks": output.looks}
        elif isinstance(output, dict):
            # `masked` only when masks were asked for: older cores do not know it.
            body["pairs"] = [
                {"other": other, **{k: v for k, v in asdict(pair).items() if k != "masked"}}
                | ({"masked": pair.masked} if pair.masked is not None else {})
                for other, pair in output.items()
            ]
        elif isinstance(output, Embedding):
            data = base64.b64encode(output.data).decode("ascii")
            body["embedding"] = {"dim": output.dim, "data": data}
        else:
            body["candidates"] = [asdict(c) for c in output]
        await self._call("POST", f"/jobs/{job_id}/result", json=body)

    async def state(
        self, state: str, module: str | None, cache: dict[str, Any] | None = None
    ) -> None:
        """Tells the core what this worker is doing (older cores answer 404), and with `cache`
        the state of its cache (cores before 0.16 leave it out)."""
        body: dict[str, Any] = {"state": state, "module": module}
        if cache is not None:
            body["cache"] = cache
        await self._call("POST", "/state", json=body)

    async def bye(self) -> None:
        """Tells the core this worker stops, so that it is not shown as available."""
        await self._call("POST", "/bye")

    async def fail(self, job_id: UUID, error: str, retry: bool, code: str) -> None:
        body = {"error": error, "retry": retry, "code": code}
        await self._call("POST", f"/jobs/{job_id}/fail", json=body)

    async def _call(self, method: str, path: str, **kwargs: Any) -> httpx2.Response:
        headers = {"X-Worker-Id": str(self.worker_id)} if self.worker_id else {}
        try:
            response = await self._http.request(method, path, headers=headers, **kwargs)
        except httpx2.HTTPError as exc:
            raise CoreError(f"{method} {path}: {type(exc).__name__}") from exc
        if response.is_success:
            return response
        code = _code(response)
        if response.status_code == 401 and code == "worker_unknown":
            raise WorkerUnknown(code)
        if response.status_code == 409 and code == "lease_lost":
            raise LeaseLost(code)
        if response.status_code == 404 and code == "other_unavailable":
            raise OtherUnavailable(code)
        if response.status_code == 410 and code == "image_unavailable":
            raise ImageUnavailable(_param(response, "reason") or code)
        if response.status_code == 503 and code == "immich_unreachable":
            raise ImmichUnreachable(code)
        if response.status_code == 409 and code == "worker_name_taken":
            raise NameTaken(code)
        if response.status_code == 409 and code == "worker_too_old":
            raise WorkerTooOld(code)
        if response.status_code == 409 and code == "core_too_old":
            raise CoreTooOld(code)
        if response.status_code == 404 and path == "/register":
            raise NotSteward(f"{method} {path}: HTTP 404")
        error = CoreRefused(f"{method} {path}: HTTP {response.status_code} {code}")
        error.status = response.status_code
        raise error


def _param(response: httpx2.Response, name: str) -> str:
    try:
        return str(response.json().get("params", {}).get(name, ""))
    except (ValueError, AttributeError):
        return ""


def _code(response: httpx2.Response) -> str:
    try:
        return str(response.json().get("code", ""))
    except ValueError:
        return response.text[:200]
