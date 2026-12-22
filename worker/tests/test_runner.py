# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx2
import pytest

from steward_worker.cache import FeatureCache
from steward_worker.client import (
    MIN_CORE_PROTOCOL,
    CoreClient,
    CoreTooOld,
    ImmichUnreachable,
    NameTaken,
    NotSteward,
    WorkerTooOld,
)
from steward_worker.modules import Candidate, PermanentError
from steward_worker.runner import GpuLost, Worker, WorkerConfig, gpu_lost

TOKEN = "secret"


@dataclass
class FakeCore:
    """The worker API of the core, in memory."""

    jobs: list[dict[str, Any]] = field(default_factory=list)
    results: dict[str, dict[str, Any]] = field(default_factory=dict)
    failures: dict[str, dict[str, Any]] = field(default_factory=dict)
    registrations: int = 0
    known_workers: set[str] = field(default_factory=set)
    lose_lease: bool = False
    # Status and body of the answers to /image and /result instead of success.
    image_error: tuple[int, dict[str, Any]] | None = None
    result_error: tuple[int, dict[str, Any]] | None = None
    goodbyes: int = 0
    name_taken: bool = False
    instances: list[str] = field(default_factory=list)
    # (state, module) the worker reported, in order; None: the core is too old to take them.
    states: list[tuple[str, str | None]] | None = field(default_factory=list)
    # The summaries of the cache sent with the states (None: none with that state).
    caches: list[dict[str, Any] | None] = field(default_factory=list)
    core_version: str | None = None
    worker_recommended: str | None = None
    # Photos to compare with that the core cannot hand out.
    missing_others: set[str] = field(default_factory=set)
    # Photos of the locked folder ("" for the photo of the job): sent with no-store (D-262).
    locked: set[str] = field(default_factory=set)
    # The photos to compare with the worker fetched, in order.
    fetched: list[str] = field(default_factory=list)

    def add_job(
        self,
        module: str = "stub",
        others: list[str] | None = None,
        fingerprints: dict[str, str] | None = None,
    ) -> str:
        job_id = str(uuid.uuid4())
        job: dict[str, Any] = {"job_id": job_id, "module": module, "asset_id": str(uuid.uuid4())}
        if others is not None:
            job["others"] = others
        if fingerprints is not None:
            job["fingerprints"] = fingerprints
        self.jobs.append(job)
        return job_id

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        if request.headers.get("authorization") != f"Bearer {TOKEN}":
            return httpx2.Response(401, json={"code": "worker_unauthorized"})
        path = request.url.path.removeprefix("/api/worker")
        if path == "/bye":
            self.goodbyes += 1
            return httpx2.Response(204)
        if path == "/register":
            if self.name_taken:
                return httpx2.Response(409, json={"code": "worker_name_taken"})
            self.registrations += 1
            self.instances.append(json.loads(request.content)["instance_id"])
            worker_id = str(uuid.uuid4())
            self.known_workers.add(worker_id)
            answer = {"worker_id": worker_id, "lease_seconds": 30}
            if self.core_version:
                answer["core_version"] = self.core_version
            if self.worker_recommended:
                answer["worker_recommended"] = self.worker_recommended
            return httpx2.Response(200, json=answer)
        if request.headers.get("x-worker-id") not in self.known_workers:
            return httpx2.Response(401, json={"code": "worker_unknown"})
        if path == "/state":
            if self.states is None:
                return httpx2.Response(404, json={"detail": "Not Found"})
            body = json.loads(request.content)
            self.states.append((body["state"], body["module"]))
            self.caches.append(body.get("cache"))
            return httpx2.Response(204)
        if path == "/lease":
            modules = json.loads(request.content)["modules"]
            job = next((j for j in self.jobs if j["module"] in modules), None)
            if job is None:
                return httpx2.Response(204)
            self.jobs.remove(job)
            return httpx2.Response(200, json=job | {"attempt": 1, "lease_seconds": 30})
        job_id = path.split("/")[2]
        if path.endswith("/image"):
            if self.image_error:
                return httpx2.Response(self.image_error[0], json=self.image_error[1])
            other = request.url.params.get("other")
            if other:
                self.fetched.append(other)
            if other in self.missing_others:
                return httpx2.Response(404, json={"code": "other_unavailable"})
            return httpx2.Response(
                200,
                content=f"image-{other}".encode() if other else b"image-bytes",
                headers={"Cache-Control": "no-store"} if (other or "") in self.locked else {},
            )
        if self.lose_lease:
            return httpx2.Response(409, json={"code": "lease_lost"})
        if path.endswith("/result"):
            if self.result_error:
                return httpx2.Response(self.result_error[0], json=self.result_error[1])
            self.results[job_id] = json.loads(request.content)
        elif path.endswith("/fail"):
            self.failures[job_id] = json.loads(request.content)
        return httpx2.Response(204)


class StubModule:
    id = "stub"
    version = "3"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.loads = self.unloads = 0
        self.images: list[bytes] = []

    def load(self) -> None:
        self.loads += 1

    def unload(self) -> None:
        self.unloads += 1

    def run(self, image: bytes) -> list[Candidate]:
        self.images.append(image)
        if self.error:
            raise self.error
        return [Candidate(latitude=42.4, longitude=18.7, score=0.9, radius_m=1000)]


def make_worker(
    core: FakeCore,
    module: StubModule,
    busy: bool = False,
    unload_after_s: float = 600,
    real_sleep: bool = False,
    cache: FeatureCache | None = None,
) -> tuple[Worker, CoreClient]:
    client = CoreClient("http://core.test", TOKEN, transport=httpx2.MockTransport(core.handler))
    config = WorkerConfig(name="test", unload_after_s=unload_after_s)

    async def no_sleep(_: float) -> None:
        pass

    worker = Worker(
        client,
        {"stub": module},
        config,
        sleep=None if real_sleep else no_sleep,
        busy=lambda _: busy,
        cache=cache,
    )
    return worker, client


def test_runs_a_job_and_reports_the_result() -> None:
    core, module = FakeCore(), StubModule()
    job_id = core.add_job()
    worker, _ = make_worker(core, module)

    assert asyncio.run(worker.run_once()) is True
    assert module.images == [b"image-bytes"]
    assert module.loads == 1
    result = core.results[job_id]
    assert result["module_version"] == "3"
    assert result["candidates"][0] == {
        "latitude": 42.4,
        "longitude": 18.7,
        "score": 0.9,
        "radius_m": 1000,
        "kind": "point",
        "evidence": {},
    }
    assert asyncio.run(worker.run_once()) is False  # queue is empty


def test_module_errors_are_reported_for_retry() -> None:
    core = FakeCore()
    retry_job = core.add_job()
    worker, _ = make_worker(core, StubModule(RuntimeError("out of memory")))
    asyncio.run(worker.run_once())
    assert core.failures[retry_job] == {
        "error": "RuntimeError: out of memory",
        "retry": True,
        "code": "module_error",
    }

    hopeless = FakeCore()
    job = hopeless.add_job()
    worker, _ = make_worker(hopeless, StubModule(PermanentError("not an image")))
    asyncio.run(worker.run_once())
    assert hopeless.failures[job]["retry"] is False
    assert hopeless.failures[job]["code"] == "image_invalid"


def test_nan_from_a_model_is_told_in_plain_words() -> None:
    class Broken(StubModule):
        def run(self, image: bytes) -> list[Candidate]:
            return [Candidate(1.0, 2.0, 0.5, radius_m=float("nan"))]

    core = FakeCore()
    job_id = core.add_job()
    worker, _ = make_worker(core, Broken())
    asyncio.run(worker.run_once())
    assert not core.results
    failure = core.failures[job_id]
    assert "NaN or infinity" in failure["error"]
    assert (failure["code"], failure["retry"]) == ("module_error", True)


class AcceleratorError(RuntimeError):
    """As torch raises it after the driver reset the GPU (the name is what counts)."""


@pytest.mark.parametrize(
    "error",
    [
        AcceleratorError("CUDA error: unspecified launch failure"),
        RuntimeError("CUDA error: unspecified launch failure\nCUDA kernel errors might be ..."),
    ],
)
def test_a_lost_gpu_stops_the_worker_and_spends_no_attempt(error: Exception) -> None:
    core = FakeCore()
    job = core.add_job()
    core.add_job()
    worker, _ = make_worker(core, StubModule(error))

    with pytest.raises(GpuLost):
        asyncio.run(worker.run_forever())
    # Not failed: the goodbye gives the job back with its attempt (the core requeues it).
    assert job not in core.failures
    assert core.goodbyes == 1
    # No job after it.
    assert len(core.jobs) == 1


def test_running_out_of_gpu_memory_fails_only_the_job() -> None:
    assert not gpu_lost(RuntimeError("CUDA error: out of memory"))
    assert not gpu_lost(RuntimeError("something else"))
    try:
        try:
            raise AcceleratorError("CUDA error: an illegal memory access was encountered")
        except AcceleratorError as inner:
            raise ValueError("while matching") from inner
    except ValueError as outer:
        assert gpu_lost(outer)


def test_photo_the_core_cannot_give_is_dropped() -> None:
    body = {"code": "image_unavailable", "params": {"reason": "image_unavailable"}}
    core = FakeCore(image_error=(410, body))
    core.add_job()
    module = StubModule()
    worker, _ = make_worker(core, module)
    assert asyncio.run(worker.run_once()) is True
    # The core has recorded the failure itself; the module never ran.
    assert (core.results, core.failures, module.loads) == ({}, {}, 0)


def test_unreachable_immich_makes_the_worker_wait() -> None:
    core = FakeCore(image_error=(503, {"code": "immich_unreachable", "params": {}}))
    core.add_job()
    worker, _ = make_worker(core, StubModule())
    with pytest.raises(ImmichUnreachable):
        asyncio.run(worker.run_once())
    assert core.failures == {}


def test_refused_result_is_reported_as_a_failure() -> None:
    core = FakeCore(result_error=(422, {"code": "validation_error", "params": {}}))
    job_id = core.add_job()
    worker, _ = make_worker(core, StubModule())
    assert asyncio.run(worker.run_once()) is True
    failure = core.failures[job_id]
    assert (failure["retry"], failure["code"]) == (True, "worker_error")
    assert "HTTP 422" in failure["error"]


def test_lost_lease_drops_the_job_quietly() -> None:
    core = FakeCore(lose_lease=True)
    core.add_job()
    worker, _ = make_worker(core, StubModule())
    assert asyncio.run(worker.run_once()) is True
    assert core.results == {}


def test_registers_again_when_the_core_forgets_the_worker() -> None:
    core = FakeCore()
    worker, _ = make_worker(core, StubModule())
    asyncio.run(worker.run_once())
    core.known_workers.clear()  # the core database was reset
    job_id = core.add_job()

    async def twice() -> None:
        await worker.run_once()  # gets worker_unknown
        await worker.run_once()  # registers again and works

    asyncio.run(twice())
    assert core.registrations == 2
    assert job_id in core.results


def test_waits_while_the_system_is_busy() -> None:
    core = FakeCore()
    core.add_job()
    worker, _ = make_worker(core, StubModule(), busy=True)
    assert asyncio.run(worker.run_once()) is False
    assert core.jobs  # nothing was leased


def test_idle_modules_are_unloaded() -> None:
    core, module = FakeCore(), StubModule()
    core.add_job()
    # Below zero: on Windows the monotonic clock may not move between two calls.
    worker, _ = make_worker(core, module, unload_after_s=-1)

    async def scenario() -> None:
        await worker.run_once()
        worker._unload_idle(force=True)
        core.add_job()
        await worker.run_once()

    asyncio.run(scenario())
    assert (module.loads, module.unloads) == (2, 1)


def test_run_forever_stops_cleanly() -> None:
    core, module = FakeCore(), StubModule()
    # The real sleep: waiting must be interruptible by stop().
    worker, _ = make_worker(core, module, real_sleep=True)

    async def scenario() -> None:
        task = asyncio.create_task(worker.run_forever())
        await asyncio.sleep(0.05)
        worker.stop()
        await asyncio.wait_for(task, timeout=2)

    asyncio.run(scenario())
    assert core.goodbyes == 1  # the core stops counting it as available


@pytest.mark.parametrize("value", [None, 1e9])
def test_system_busy_without_limit_or_with_a_high_one(value: float | None) -> None:
    from steward_worker.load import system_busy

    assert system_busy(value) is False


def test_the_same_process_keeps_its_instance_id() -> None:
    core = FakeCore()
    worker, _ = make_worker(core, StubModule())
    asyncio.run(worker.run_once())
    core.known_workers.clear()
    asyncio.run(worker.run_once())  # registers again
    asyncio.run(worker.run_once())
    assert len(core.instances) == 2
    assert core.instances[0] == core.instances[1]


def test_taken_name_is_reported() -> None:
    worker, _ = make_worker(FakeCore(name_taken=True), StubModule())
    with pytest.raises(NameTaken):
        asyncio.run(worker.run_once())


def test_something_else_at_the_core_address_is_told_apart() -> None:
    # Immich itself, for example, when the port of the core is mixed up with its port.
    def immich(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(404, json={"message": "Cannot POST /api/worker/register"})

    client = CoreClient("http://immich.test:2283/", TOKEN, transport=httpx2.MockTransport(immich))
    assert client.core_url == "http://immich.test:2283"
    with pytest.raises(NotSteward):
        asyncio.run(client.register("test", ["stub"], "cpu", "0"))


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (httpx2.Response(409, json={"code": "worker_too_old"}), WorkerTooOld),
        (httpx2.Response(409, json={"code": "core_too_old"}), CoreTooOld),
        # A core that takes the worker but speaks an older protocol than it needs.
        (
            httpx2.Response(
                200,
                json={
                    "worker_id": str(uuid.uuid4()),
                    "lease_seconds": 300,
                    "protocol_version": MIN_CORE_PROTOCOL - 1,
                },
            ),
            CoreTooOld,
        ),
    ],
)
def test_the_side_to_update_is_told(answer: httpx2.Response, error: type[Exception]) -> None:
    client = CoreClient("http://core.test", TOKEN, transport=httpx2.MockTransport(lambda _: answer))
    with pytest.raises(error):
        asyncio.run(client.register("test", ["stub"], "cpu", "0"))


def test_cores_before_the_protocol_check_are_taken() -> None:
    # Cores before 0.6.0 do not say their protocol in the answer.
    answer = httpx2.Response(200, json={"worker_id": str(uuid.uuid4()), "lease_seconds": 300})
    client = CoreClient("http://core.test", TOKEN, transport=httpx2.MockTransport(lambda _: answer))
    asyncio.run(client.register("test", ["stub"], "cpu", "0"))
    assert client.worker_id is not None


def test_one_model_at_a_time() -> None:
    core = FakeCore()
    first, second = StubModule(), StubModule()
    second.id = "other"
    core.add_job("stub")
    core.add_job("other")
    core.add_job("other")
    client = CoreClient("http://core.test", TOKEN, transport=httpx2.MockTransport(core.handler))

    async def no_sleep(_: float) -> None:
        pass

    config = WorkerConfig(name="test", one_model=True)
    worker = Worker(
        client, {"stub": first, "other": second}, config, sleep=no_sleep, busy=lambda _: False
    )
    for _ in range(3):
        asyncio.run(worker.run_once())
    # The first model is freed before the second one is loaded, and only once.
    assert (first.loads, first.unloads) == (1, 1)
    assert (second.loads, second.unloads) == (1, 0)


class DownloadingModule(StubModule):
    def __init__(self) -> None:
        super().__init__()
        self.cached = False

    def weights_cached(self) -> bool:
        return self.cached

    def load(self) -> None:
        super().load()
        self.cached = True


def test_tells_the_core_what_it_is_doing() -> None:
    core, module = FakeCore(), DownloadingModule()
    core.add_job()
    worker, _ = make_worker(core, module)

    async def scenario() -> None:
        assert await worker.run_once() is True  # first start: the weights are downloaded
        assert await worker.run_once() is False
        assert await worker.run_once() is False  # the same state is not sent again
        worker._unload_idle(force=True)
        core.add_job()
        assert await worker.run_once() is True  # loaded again, from the cache

    asyncio.run(scenario())
    assert core.states == [
        ("downloading", "stub"),
        ("working", "stub"),
        ("idle", None),
        ("loading", "stub"),
        ("working", "stub"),
    ]


def test_busy_system_is_reported() -> None:
    core = FakeCore()
    worker, _ = make_worker(core, StubModule(), busy=True)
    asyncio.run(worker.run_once())
    assert core.states == [("busy", None)]


def test_an_older_core_without_states_still_gets_the_work() -> None:
    core, module = FakeCore(states=None), StubModule()
    job_id = core.add_job()
    worker, _ = make_worker(core, module)

    async def scenario() -> None:
        assert await worker.run_once() is True
        assert await worker.run_once() is False

    asyncio.run(scenario())
    assert job_id in core.results
    assert worker._report_states is False


def test_stop_says_goodbye_before_the_job_ends() -> None:
    core = FakeCore()
    core.add_job()
    started = asyncio.Event()
    loops: list[asyncio.AbstractEventLoop] = []

    class SlowModule(StubModule):
        def run(self, image: bytes) -> list[Candidate]:
            loops[0].call_soon_threadsafe(started.set)
            time.sleep(0.3)
            return super().run(image)

    module = SlowModule()
    worker, _ = make_worker(core, module, real_sleep=True)

    async def scenario() -> None:
        loops.append(asyncio.get_running_loop())
        task = asyncio.create_task(worker.run_forever())
        await started.wait()
        worker.stop()
        await asyncio.sleep(0.1)
        assert core.goodbyes == 1  # while the photo is still being worked on
        await asyncio.wait_for(task, timeout=2)

    asyncio.run(scenario())
    assert core.goodbyes == 1  # not twice


def test_the_worker_id_outlives_a_restart(tmp_path: Path) -> None:
    from steward_worker.instance_id import load_instance_id

    path = tmp_path / "ids" / "server.id"
    first = load_instance_id(path)
    assert load_instance_id(path) == first
    path.write_text("not an id")
    assert load_instance_id(path) != first  # a broken file is replaced


@pytest.mark.parametrize(
    ("recommended", "says"),
    [
        ("99.0.0", "recommends a newer worker than this one"),
        ("0.0.1", None),  # a newer core that does not need a newer worker says nothing
        (None, None),  # cores before 0.7.0 recommend nothing
    ],
)
def test_an_update_is_asked_only_when_recommended(
    recommended: str | None, says: str | None, caplog: pytest.LogCaptureFixture
) -> None:
    core = FakeCore(core_version="99.0.0", worker_recommended=recommended)
    worker, _ = make_worker(core, StubModule())
    with caplog.at_level("WARNING"):
        asyncio.run(worker.run_once())
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    if says is None:
        assert not warnings
    else:
        assert any(says in message and "v99.0.0" in message for message in warnings)
