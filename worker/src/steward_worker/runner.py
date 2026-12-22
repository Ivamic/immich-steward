# SPDX-License-Identifier: AGPL-3.0-or-later
"""Main loop of the worker: register, lease a job, run the module, report, repeat.

The worker only makes outgoing requests, so it can run behind NAT (a laptop) and come and go:
a job it took and never finished returns to the queue when the lease runs out.
"""

import asyncio
import contextlib
import functools
import inspect
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from steward_worker import __version__
from steward_worker.cache import FeatureCache, digest
from steward_worker.client import (
    CoreClient,
    CoreError,
    CoreRefused,
    CoreTooOld,
    ImageUnavailable,
    ImmichUnreachable,
    LeasedJob,
    LeaseLost,
    NameTaken,
    NotSteward,
    OtherUnavailable,
    WorkerTooOld,
    WorkerUnknown,
)
from steward_worker.load import system_busy
from steward_worker.modules import (
    Deferred,
    Embedding,
    Objects,
    Orientation,
    PairMatch,
    PairModule,
    PermanentError,
    WorkerModule,
    require_finite,
)
from steward_worker.versions import is_newer, update_hint

log = logging.getLogger(__name__)

# Waiting when there is nothing to do grows from the first value to the second.
IDLE_WAIT_S = (2.0, 30.0)
BUSY_WAIT_S = 30.0
ERROR_WAIT_S = 10.0
# Waiting for an update of the other side.
UPDATE_WAIT_S = 60.0

# What the worker tells the core it is doing, for the people waiting for it: loading a model
# takes a minute or more on a CPU, and the first start downloads gigabytes.
IDLE = "idle"
BUSY = "busy"
DOWNLOADING = "downloading"
LOADING = "loading"
WORKING = "working"


# Images to compare with, fetched at the same time.
OTHERS_AT_ONCE = 6
# The state of the cache goes to the core at most this often, and only when it changed (D-264).
CACHE_EVERY_S = 60.0


class GpuLost(Exception):
    """The GPU stopped working for this process (the driver reset it, say): every job would fail
    at once, so the worker stops; a new process gets a working GPU again."""


def gpu_lost(exc: BaseException | None) -> bool:
    """Whether the error, or one it came from, is a CUDA error that leaves the process without
    its GPU: "unspecified launch failure" and the like are sticky, every call fails after them
    (2026-12-04: Windows reset the driver, nvlddmkm 153). Running out of memory is not: the next
    job may fit."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = str(exc)
        if "out of memory" not in text.lower() and (
            type(exc).__name__ == "AcceleratorError"
            or (isinstance(exc, RuntimeError) and ("CUDA error" in text or "CUDA_ERROR" in text))
        ):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


@dataclass
class WorkerConfig:
    name: str
    device: str = "cpu"
    # Skip leasing while the load average per CPU is above this (None: never).
    max_load: float | None = None
    # Free a model's memory after this long without jobs (NFR-03).
    unload_after_s: float = 600.0
    # Keep one model in memory at a time: another one is loaded only after the current one is
    # freed (for machines short of memory; switching costs a reload).
    one_model: bool = False


class Worker:
    def __init__(
        self,
        client: CoreClient,
        modules: dict[str, WorkerModule | PairModule],
        config: WorkerConfig,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        busy: Callable[[float | None], bool] = system_busy,
        cache: FeatureCache | None = None,
    ) -> None:
        self._client = client
        self._cache = cache
        self._modules = modules
        self._config = config
        self._busy = busy
        self._stop = asyncio.Event()
        self._sleep = sleep or self._interruptible_sleep
        self._loaded: dict[str, float] = {}  # module id -> last use (monotonic)
        self._idle_wait = IDLE_WAIT_S[0]
        self._registered = False
        # The state the core knows; False once the core turned out not to take states.
        self._reported: tuple[str, str | None] | None = None
        self._report_states = True
        self._goodbye: asyncio.Task[None] | None = None
        # The summary of the cache the core has, and when it was sent (monotonic).
        self._cache_sent: dict[str, Any] | None = None
        self._cache_sent_at: float | None = None

    def stop(self) -> None:
        """Stops after the current job, but says goodbye at once: the core gives the job to
        another worker, and the name is free for a new start even if this process is killed
        before the job ends (Docker waits 10 s; a photo on a slow CPU takes longer)."""
        self._stop.set()
        if self._registered and self._goodbye is None:
            with contextlib.suppress(RuntimeError):  # no event loop: run_forever says it
                self._goodbye = asyncio.get_running_loop().create_task(self._say_goodbye())

    async def run_forever(self) -> None:
        log.info("worker %s with modules %s", self._config.name, ", ".join(self._modules))
        while not self._stop.is_set():
            try:
                worked = await self.run_once()
            except NameTaken:
                log.warning(
                    "another running worker is called %s: give this one a name of its own "
                    "(--name or STEWARD_WORKER_NAME); retrying in %.0f s",
                    self._config.name,
                    ERROR_WAIT_S,
                )
                await self._sleep(ERROR_WAIT_S)
                continue
            except NotSteward:
                log.warning(
                    "%s is not an immich-steward core (no worker API there): check the address "
                    "and the port (--core / STEWARD_CORE_URL; Immich is usually on 2283, the app "
                    "on 8780); retrying in %.0f s",
                    self._client.core_url,
                    ERROR_WAIT_S,
                )
                await self._sleep(ERROR_WAIT_S)
                continue
            except WorkerTooOld:
                log.warning(
                    "the core no longer works with this version of the worker (%s): update the "
                    "worker (see Workers in the documentation); retrying in %.0f s",
                    __version__,
                    UPDATE_WAIT_S,
                )
                await self._sleep(UPDATE_WAIT_S)
                continue
            except CoreTooOld:
                log.warning(
                    "this worker (%s) needs a newer core: update the app on the server "
                    "(docker compose pull && docker compose up -d); retrying in %.0f s",
                    __version__,
                    UPDATE_WAIT_S,
                )
                await self._sleep(UPDATE_WAIT_S)
                continue
            except ImmichUnreachable:
                log.warning("the core cannot reach Immich; retrying in %.0f s", ERROR_WAIT_S)
                await self._sleep(ERROR_WAIT_S)
                continue
            except CoreError as exc:
                log.warning("core: %s; retrying in %.0f s", exc, ERROR_WAIT_S)
                await self._sleep(ERROR_WAIT_S)
                continue
            except GpuLost as exc:
                log.error(
                    "GPU context lost (%s): the GPU no longer works for this process, so the "
                    "worker stops instead of failing every job; restart the worker (a service "
                    "or a loop in the start file can do it by itself, see Workers in the "
                    "documentation). The job goes back to the queue.",
                    exc,
                )
                self.stop()
                if self._goodbye is not None:
                    await self._goodbye
                raise
            if worked:
                self._idle_wait = IDLE_WAIT_S[0]
            else:
                self._unload_idle()
                await self._sleep(self._idle_wait)
                self._idle_wait = min(self._idle_wait * 2, IDLE_WAIT_S[1])
        self._unload_idle(force=True)
        if self._goodbye is not None:
            await self._goodbye
        elif self._registered:
            await self._say_goodbye()
        if self._registered:
            log.info("stopped")

    async def _say_goodbye(self) -> None:
        with contextlib.suppress(CoreError):
            await self._client.bye()

    async def run_once(self) -> bool:
        """Takes and processes one job; False when there was nothing to do (or no capacity)."""
        if not self._registered:
            await self._register()
        if self._busy(self._config.max_load):
            log.info("system busy, waiting %.0f s", BUSY_WAIT_S)
            await self._report(BUSY)
            await self._sleep(BUSY_WAIT_S)
            return False
        try:
            job = await self._client.lease(list(self._modules))
        except WorkerUnknown:
            self._registered = False
            return True  # register and try again right away
        if job is None:
            await self._report(IDLE)
            return False
        await self._process(job)
        return True

    async def _register(self) -> None:
        await self._client.register(
            self._config.name, list(self._modules), self._config.device, __version__
        )
        self._registered = True
        self._reported = None  # the core forgets the state of a worker that registers
        log.info("registered with the core as %s", self._client.worker_id)
        self._compare_versions()

    def _compare_versions(self) -> None:
        """Says in the log when the core recommends a newer worker than this one, with the
        commands to update to the core's version. Checked at every registration, so also after
        the core was updated while the worker kept running. A worker the core does not mind
        (the same major version) is not asked: not every release changes the worker."""
        core, recommended = self._client.core_version, self._client.worker_recommended
        if core is None or recommended is None or not is_newer(recommended, __version__):
            return
        log.warning(
            "the app on the server (%s) recommends a newer worker than this one (%s): %s",
            core,
            __version__,
            update_hint(core),
        )

    async def _report(self, state: str, module: str | None = None) -> None:
        """Tells the core what the worker is doing, when that changes, and the state of its
        cache once a minute when that changed. Never fails the work."""
        # After goodbye: any request would show the worker as connected again.
        if not self._report_states or self._stop.is_set():
            return
        cache = self._cache_due()
        if self._reported == (state, module) and cache is None:
            return
        try:
            await self._client.state(state, module, cache)
        except CoreRefused as exc:
            if exc.status == 404:
                self._report_states = False  # an older core
            else:
                log.warning("cannot tell the core the state: %s", exc)
            return
        except CoreError as exc:
            log.warning("cannot tell the core the state: %s", exc)
            return
        self._reported = (state, module)
        if cache is not None:
            self._cache_sent, self._cache_sent_at = cache, time.monotonic()

    def _cache_due(self) -> dict[str, Any] | None:
        """The summary of the cache, when a minute has passed since the last and it changed."""
        if self._cache is None:
            return None
        now = time.monotonic()
        if self._cache_sent_at is not None and now - self._cache_sent_at < CACHE_EVERY_S:
            return None
        summary = self._cache.summary()
        if summary == self._cache_sent:
            self._cache_sent_at = now
            return None
        return summary

    async def _process(self, job: LeasedJob) -> None:
        module = self._modules[job.module]
        log.info(
            "job %s: %s for asset %s (attempt %d)",
            job.job_id,
            job.module,
            job.asset_id,
            job.attempt,
        )
        heartbeat = asyncio.create_task(self._heartbeat(job))
        try:
            image, keep = await self._client.image_kept(job.job_id)
            if job.module not in self._loaded:
                if self._config.one_model:
                    self._unload_idle(force=True)
                cached = getattr(module, "weights_cached", None)
                if cached is not None and not await asyncio.to_thread(cached):
                    log.info("downloading the model of module %s (only the first time)", job.module)
                    await self._report(DOWNLOADING, job.module)
                else:
                    log.info("loading module %s", job.module)
                    await self._report(LOADING, job.module)
                await asyncio.to_thread(module.load)
            self._loaded[job.module] = time.monotonic()
            await self._report(WORKING, job.module)
            started = time.monotonic()
            output: list[Any] | Embedding | Orientation | Objects | dict[str, PairMatch]
            if isinstance(module, PairModule):
                output = await self._compare(job, module, image, keep)
            else:
                output = await asyncio.to_thread(module.run, image)
            self._loaded[job.module] = time.monotonic()
            require_finite(output)
            await self._client.result(job.job_id, module.version, output)
            log.info(
                "job %s done in %.1f s: %s",
                job.job_id,
                time.monotonic() - started,
                f"a vector of {output.dim} numbers"
                if isinstance(output, Embedding)
                else f"turn {max(range(4), key=lambda c: output.probs[c]) * 90} deg ccw"
                if isinstance(output, Orientation)
                else f"{sum(int(g['count']) for g in output.groups.values())} objects found"
                if isinstance(output, Objects)
                else f"compared with {len(output)} photos"
                if isinstance(output, dict)
                else f"{len(output)} candidates",
            )
        except LeaseLost:
            log.warning("job %s: lease lost, dropping it", job.job_id)
        except ImageUnavailable as exc:
            log.warning("job %s: the core cannot get the photo from Immich (%s)", job.job_id, exc)
        except ImmichUnreachable:
            raise  # the job is back in the queue; wait before the next one
        except CoreRefused as exc:
            # E.g. the core refused the result: tell it, or the job waits for its lease to end.
            log.warning("job %s: %s", job.job_id, exc)
            with contextlib.suppress(CoreError):
                await self._client.fail(job.job_id, str(exc), retry=True, code="worker_error")
        except CoreError:
            raise
        except Exception as exc:
            if gpu_lost(exc):
                # Not the job's fault: it goes back to the queue with the goodbye, its attempt
                # given back (`run_forever`).
                raise GpuLost(f"{type(exc).__name__}: {exc}") from exc
            log.exception("job %s failed", job.job_id)
            permanent = isinstance(exc, PermanentError)
            with contextlib.suppress(LeaseLost):
                await self._client.fail(
                    job.job_id,
                    f"{type(exc).__name__}: {exc}",
                    retry=not permanent,
                    code="image_invalid" if permanent else "module_error",
                )
        finally:
            heartbeat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat

    async def _compare(
        self, job: LeasedJob, module: PairModule, image: bytes, keep: bool = True
    ) -> dict[str, PairMatch]:
        """The job's photo against the photos the core named; a photo that cannot be had or
        read is left out, the rest still count. They are fetched a few at a time: street-level
        images come from their providers through the core, a second or so each."""
        started = time.monotonic()
        gate = asyncio.Semaphore(OTHERS_AT_ONCE)
        loop = asyncio.get_running_loop()
        # Photos fetched before, by their fingerprints (D-266): not fetched now, only when the
        # module finds the cache lacks something of them.
        known: dict[str, str] = {}
        if self._cache is not None and getattr(module, "takes_deferred", False):
            for other in job.others:
                mark = job.fingerprints.get(other)
                source = self._cache.source_of(mark) if mark else None
                if source is not None:
                    known[other] = source

        async def fetch(other: str) -> tuple[bytes, bool] | None:
            async with gate:
                try:
                    return await self._client.image_kept(job.job_id, other)
                except OtherUnavailable:
                    log.info("job %s: %s cannot be had, skipping it", job.job_id, other)
                    return None

        def fetch_later(other: str) -> bytes:
            # In the thread of the module, while the loop waits for it.
            try:
                data, _ = asyncio.run_coroutine_threadsafe(
                    self._client.image_kept(job.job_id, other), loop
                ).result()
            except OtherUnavailable as exc:
                raise PermanentError(f"{other} cannot be had") from exc
            return data

        now = [other for other in job.others if other not in known]
        fetched = dict(
            zip(now, await asyncio.gather(*(fetch(other) for other in now)), strict=True)
        )
        others: dict[str, bytes | Deferred] = {}
        for other in job.others:
            if other in known:
                others[other] = Deferred(known[other], functools.partial(fetch_later, other))
            elif (found := fetched[other]) is not None:
                others[other] = found[0]
                mark = job.fingerprints.get(other)
                if mark and found[1] and self._cache is not None:
                    self._cache.learn(mark, digest(found[0]))
        # Photos of the locked folder: nothing of them on the disk (D-262).
        private = [digest(found[0]) for found in fetched.values() if found and not found[1]]
        if not keep:
            private.append(digest(image))
        log.info(
            "job %s: %d of %d to compare with fetched in %.1f s, %d known from earlier jobs",
            job.job_id,
            sum(found is not None for found in fetched.values()),
            len(job.others),
            time.monotonic() - started,
            len(known),
        )
        # Masks only for a module that takes them (`details`, D-248).
        compare: Any = module.compare
        if job.masks and "masks" in inspect.signature(compare).parameters:
            compare = functools.partial(compare, masks=job.masks)
        with self._cache.private(private) if self._cache else contextlib.nullcontext():
            if self._cache:
                self._cache.tally.reset()
            pairs = await asyncio.to_thread(compare, image, list(others.values()))
        if self._cache and self._cache.tally.found:
            # Where the time went, and what the cache gave (no names of photos).
            log.info("job %s: %s", job.job_id, self._cache.tally.line())
        return {other: pair for other, pair in zip(others, pairs, strict=True) if pair is not None}

    async def _heartbeat(self, job: LeasedJob) -> None:
        """Extends the lease while the module works (a slow CPU may need longer than one)."""
        while True:
            await asyncio.sleep(job.lease_seconds / 3)
            try:
                await self._client.heartbeat(job.job_id)
            except CoreError as exc:
                log.warning("job %s: heartbeat failed: %s", job.job_id, exc)

    def _unload_idle(self, force: bool = False) -> None:
        now = time.monotonic()
        for module_id, last_used in list(self._loaded.items()):
            if force or now - last_used > self._config.unload_after_s:
                log.info("unloading module %s", module_id)
                self._modules[module_id].unload()
                del self._loaded[module_id]

    async def _interruptible_sleep(self, seconds: float) -> None:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._stop.wait(), timeout=seconds)
