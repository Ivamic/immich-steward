# SPDX-License-Identifier: AGPL-3.0-or-later
"""FastAPI application factory."""

import asyncio
import contextlib
import logging
import mimetypes
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from steward import __version__
from steward import street as street_links
from steward.api import (
    albums,
    assets,
    auth,
    backups,
    checks,
    clocks,
    day,
    downloads,
    groups,
    health,
    library,
    maps,
    nearby,
    partners,
    selection,
    street,
    time_writes,
    tracks,
    updates,
    worker,
)
from steward.api import locked as locked_api
from steward.api import settings as settings_api
from steward.collation import refresh_on_start
from steward.config import Settings, environment_warnings, get_settings
from steward.db import create_engine
from steward.db_problems import DatabaseProblems, database_error_handler, watch
from steward.deps import ImmichClientFactory
from steward.errors import ApiError, api_error_handler, validation_error_handler
from steward.immich import ImmichClient
from steward.immich.thumbnails import ThumbnailFetcher
from steward.immich.videos import VideoStreamer
from steward.jobs import JobRunner
from steward.worker_refusals import WorkerRefusals

log = logging.getLogger(__name__)

# Module workers (the map) are refused by browsers unless served with a JavaScript type;
# some systems do not know the .mjs extension.
mimetypes.add_type("text/javascript", ".mjs")


class SPAStaticFiles(StaticFiles):
    """Serves the built web UI; unknown paths fall back to index.html (client-side routing)."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        # `path` is OS-normalized (backslashes on Windows).
        name = path.replace("\\", "/")
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            # Unknown API paths must stay real 404s, not the UI page. So must the code of a page
            # that is gone after an update: an old tab then knows that it has to load anew.
            if exc.status_code != 404 or name.split("/", 1)[0] in ("api", "_app"):
                raise
            response = await super().get_response("index.html", scope)
        # The files named by their content never change; the page that names them is asked for
        # each time, or a browser would keep the one of the version before for a while.
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable"
            if name.startswith("_app/immutable/")
            else "no-cache"
        )
        return response


def configure_logging(level: str) -> None:
    """The messages of the app itself (`steward.*`: what was queued, synced, backed up) at the
    level of STEWARD_LOG_LEVEL, beside those of the web server. Uvicorn sets up only its own
    loggers: before 0.15.2 everything below a warning of the app was dropped."""
    app_log = logging.getLogger("steward")
    app_log.setLevel(level.upper())
    if not any(getattr(h, "steward", False) for h in app_log.handlers):
        handler = logging.StreamHandler()
        handler.steward = True  # type: ignore[attr-defined]
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        app_log.addHandler(handler)
    # Not to the root logger as well, where another handler would print it twice.
    app_log.propagate = False


def create_app(
    settings: Settings | None = None,
    immich_factory: ImmichClientFactory = ImmichClient,
    immich_transport: httpx2.AsyncBaseTransport | None = None,
) -> FastAPI:
    """`immich_factory` and `immich_transport` let tests replace the real Immich server."""
    if settings is None:
        settings = get_settings()
        configure_logging(settings.log_level)
        for warning in environment_warnings(os.environ):
            log.warning(warning)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = create_engine(settings.database_url)
        watch(app.state.engine, app.state.db_problems)
        app.state.sessionmaker = async_sessionmaker(app.state.engine, expire_on_commit=False)
        app.state.thumbnails = (
            ThumbnailFetcher(settings.immich_url, immich_transport) if settings.immich_url else None
        )
        app.state.videos = (
            VideoStreamer(settings.immich_url, immich_transport) if settings.immich_url else None
        )
        app.state.job_runner = JobRunner(
            app.state.sessionmaker,
            settings,
            immich_factory,
            update_transport=app.state.update_transport,
        )
        stop = asyncio.Event()
        runner_task = (
            asyncio.create_task(app.state.job_runner.run_forever(stop))
            if settings.run_jobs
            else None
        )
        # Indexes built by the sorting rules of an older image of the database (`collation`);
        # beside the start, not before it: the healthcheck does not wait for it.
        collation_task = (
            asyncio.create_task(refresh_on_start(app.state.engine)) if settings.run_jobs else None
        )
        try:
            yield
        finally:
            stop.set()
            if collation_task is not None:
                collation_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await collation_task
            if runner_task is not None:
                with contextlib.suppress(asyncio.CancelledError):
                    await runner_task
            if app.state.thumbnails is not None:
                await app.state.thumbnails.aclose()
            if app.state.videos is not None:
                await app.state.videos.aclose()
            await app.state.engine.dispose()

    app = FastAPI(title="immich-steward", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.worker_refusals = WorkerRefusals()
    # What the database refused that the admin can fix (its shared memory), for the Status page.
    app.state.db_problems = DatabaseProblems()
    app.state.immich_factory = immich_factory
    # Satellite map providers (key checks, usage); tests replace them with a fake.
    app.state.map_transport = None
    # Street-level images: where the previews of the images just shown are (`steward.street`).
    app.state.street_links = street_links.Links()
    # GitHub for the update check; tests replace it with a fake.
    app.state.update_transport = None
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(DBAPIError, database_error_handler)
    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(library.router, prefix="/api")
    app.include_router(groups.router, prefix="/api")
    app.include_router(assets.router, prefix="/api")
    app.include_router(albums.router, prefix="/api")
    app.include_router(downloads.router, prefix="/api")
    app.include_router(partners.router, prefix="/api")
    app.include_router(maps.router, prefix="/api")
    app.include_router(street.router, prefix="/api")
    app.include_router(nearby.router, prefix="/api")
    app.include_router(clocks.router, prefix="/api")
    app.include_router(day.router, prefix="/api")
    app.include_router(checks.router, prefix="/api")
    app.include_router(time_writes.router, prefix="/api")
    app.include_router(tracks.router, prefix="/api")
    app.include_router(selection.router, prefix="/api")
    app.include_router(worker.router, prefix="/api")
    app.include_router(updates.router, prefix="/api")
    app.include_router(backups.router, prefix="/api")
    app.include_router(settings_api.router, prefix="/api")
    app.include_router(locked_api.router, prefix="/api")

    static_dir = settings.static_dir
    if static_dir is not None and Path(static_dir, "index.html").is_file():
        app.mount("/", SPAStaticFiles(directory=static_dir, html=True), name="ui")

    return app
