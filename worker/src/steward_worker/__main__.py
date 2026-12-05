# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entry point: ``python -m steward_worker`` (or ``steward-worker``).

Settings come from the command line or from STEWARD_* environment variables. The token is read
only from the environment, so that it does not show up in the process list.
"""

import argparse
import asyncio
import contextlib
import logging
import os
import signal
import socket
import sys
from pathlib import Path
from typing import overload
from uuid import UUID

from steward_worker.cache import FeatureCache
from steward_worker.client import CoreClient, CoreError
from steward_worker.instance_id import default_path, load_instance_id
from steward_worker.modules import AVAILABLE, ModuleOptions
from steward_worker.modules.geoclip import resolve_device
from steward_worker.runner import GpuLost, Worker, WorkerConfig

log = logging.getLogger("steward_worker")
# The exit code after the GPU stopped working for the process: a restart helps.
EXIT_GPU_LOST = 3

# Renamed settings, new name -> old name: within a major version the old one keeps working, with
# a warning; drop an entry only in a new major version.
RENAMED: dict[str, str] = {}


@overload
def env(name: str, default: str) -> str: ...
@overload
def env(name: str, default: None = None) -> str | None: ...
def env(name: str, default: str | None = None) -> str | None:
    """A STEWARD_* environment variable; an empty one (`NAME=` in .env) counts as not set."""
    value = os.environ.get(name)
    old = RENAMED.get(name)
    if not value and old and os.environ.get(old):
        log.warning(
            "%s is now called %s: rename it (the old name works until the next major version)",
            old,
            name,
        )
        value = os.environ[old]
    return value or default


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    max_load = env("STEWARD_WORKER_MAX_LOAD")
    parser = argparse.ArgumentParser(
        prog="steward-worker",
        description="Runs location modules (ML models) for an immich-steward core. "
        "The token is read from STEWARD_WORKER_TOKEN.",
    )
    parser.add_argument(
        "--core",
        default=env("STEWARD_CORE_URL"),
        help="address of the immich-steward core, e.g. http://192.168.1.10:8780 (STEWARD_CORE_URL)",
    )
    parser.add_argument(
        "--modules",
        default=env("STEWARD_WORKER_MODULES", ",".join(AVAILABLE)),
        help=f"comma-separated modules to run, the first one's background jobs first "
        f"(STEWARD_WORKER_MODULES); available: {', '.join(AVAILABLE) or 'none yet'}",
    )
    parser.add_argument(
        "--one-model",
        action="store_true",
        default=env("STEWARD_WORKER_ONE_MODEL", "").lower() in ("1", "true", "yes"),
        help="keep one model in memory at a time, for machines short of memory "
        "(STEWARD_WORKER_ONE_MODEL=true)",
    )
    parser.add_argument(
        "--name",
        default=env("STEWARD_WORKER_NAME", socket.gethostname()),
        help="name shown in the core (STEWARD_WORKER_NAME, default: host name)",
    )
    parser.add_argument(
        "--max-load",
        type=float,
        default=float(max_load) if max_load else None,
        help="do not take jobs while the 1-minute load average per CPU is above this, "
        "e.g. 0.8 (STEWARD_WORKER_MAX_LOAD; Linux only)",
    )
    parser.add_argument(
        "--unload-after",
        type=float,
        default=float(env("STEWARD_WORKER_UNLOAD_AFTER_MINUTES", "10")),
        help="free model memory after this many idle minutes (STEWARD_WORKER_UNLOAD_AFTER_MINUTES)",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=int(env("STEWARD_WORKER_THREADS", "2")),
        help="CPU threads for the models (STEWARD_WORKER_THREADS); keep it low on a server "
        "shared with Immich",
    )
    parser.add_argument(
        "--device",
        default=env("STEWARD_WORKER_DEVICE", "auto"),
        choices=["auto", "cpu", "cuda"],
        help="where models run (STEWARD_WORKER_DEVICE); auto picks an NVIDIA GPU when available",
    )
    parser.add_argument(
        "--id-file",
        default=env("STEWARD_WORKER_ID_FILE"),
        help="file that keeps the id of this worker across restarts (STEWARD_WORKER_ID_FILE; "
        "default: ~/.cache/steward-worker/<name>.id)",
    )
    parser.add_argument(
        "--cache-memory",
        type=float,
        default=float(env("STEWARD_WORKER_CACHE_MEMORY_MB", "512")),
        help="MB of memory for what the models found in images, for the next time "
        "(STEWARD_WORKER_CACHE_MEMORY_MB; 0: off)",
    )
    parser.add_argument(
        "--cache-disk",
        type=float,
        default=float(env("STEWARD_WORKER_CACHE_DISK_MB", "8192")),
        help="MB of the disk for the same, kept across restarts (STEWARD_WORKER_CACHE_DISK_MB; "
        "0: off)",
    )
    parser.add_argument(
        "--cache-dir",
        default=env("STEWARD_WORKER_CACHE_DIR"),
        help="folder of that cache (STEWARD_WORKER_CACHE_DIR; default: ~/.cache/steward-worker/"
        "cache, in Docker /models/cache)",
    )
    parser.add_argument("--log-level", default=env("STEWARD_LOG_LEVEL", "info"))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    logging.basicConfig(
        level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # Every HTTP request would be logged at the info level otherwise.
    for noisy in ("httpx", "httpx2", "huggingface_hub"):
        logging.getLogger(noisy).setLevel(max(logging.WARNING, logging.getLogger().level))
    token = os.environ.get("STEWARD_WORKER_TOKEN", "")
    modules = [m.strip() for m in args.modules.split(",") if m.strip()]
    unknown = [m for m in modules if m not in AVAILABLE]
    if not args.core or not token or not modules or unknown:
        sys.exit(
            "Set the core address (--core / STEWARD_CORE_URL), STEWARD_WORKER_TOKEN and at least "
            f"one module. Unknown modules: {', '.join(unknown) or 'none'}; "
            f"available: {', '.join(AVAILABLE) or 'none yet'}."
        )
    cache = FeatureCache(
        args.cache_memory,
        args.cache_disk,
        Path(args.cache_dir)
        if args.cache_dir
        else Path.home() / ".cache" / "steward-worker" / "cache",
    )
    options = ModuleOptions(threads=args.threads, device=resolve_device(args.device), cache=cache)
    config = WorkerConfig(
        name=args.name,
        device=options.device,
        max_load=args.max_load,
        unload_after_s=args.unload_after * 60,
        one_model=args.one_model,
    )
    instance_id = load_instance_id(Path(args.id_file) if args.id_file else default_path(args.name))
    try:
        asyncio.run(_run(args.core, token, modules, options, config, instance_id))
    except GpuLost:
        # Told in the log already; a non-zero code lets a service manager start it again.
        sys.exit(EXIT_GPU_LOST)


async def _run(
    core: str,
    token: str,
    module_ids: list[str],
    options: ModuleOptions,
    config: WorkerConfig,
    instance_id: UUID,
) -> None:
    async with CoreClient(core, token, instance_id=instance_id) as client:
        worker = Worker(
            client, {m: AVAILABLE[m](options) for m in module_ids}, config, cache=options.cache
        )
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            # Windows has no signal handlers in asyncio: Ctrl+C raises KeyboardInterrupt instead.
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, worker.stop)
        try:
            await worker.run_forever()
        except asyncio.CancelledError:
            # Ctrl+C on Windows cancels the task instead of calling stop(): say goodbye here.
            worker.stop()
            with contextlib.suppress(CoreError):
                await client.bye()
            log.info("stopped")
            raise


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        main()
