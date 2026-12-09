# SPDX-License-Identifier: AGPL-3.0-or-later
"""Problems of the database the admin can fix, seen as they happen: for now its shared memory
running out.

PostgreSQL runs a large query in parallel through shared memory, in /dev/shm of its container.
Docker gives a container 64 MB there: a heavy query of the gallery beside the work of the
workers can need more, and fails ("could not resize shared memory segment ... No space left on
device"). The core cannot see the /dev/shm of the database container, so it notes the failures
instead: the Status page shows them with the fix (``shm_size`` of the ``db`` service).

Kept in memory only. The fix restarts the database (not always the core): only the failures
since the database last started count.
"""

import logging
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import event
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

log = logging.getLogger(__name__)

# disk_full and out_of_memory: PostgreSQL reports the shared memory with either.
SHARED_MEMORY_SQLSTATES = frozenset({"53100", "53200"})

SHARED_MEMORY_HINT = (
    "The database ran out of shared memory (/dev/shm of its container). Give the db service "
    "`shm_size: 256mb` in compose.yaml and run `docker compose up -d`; see "
    "docs/troubleshooting.md, 'The database ran out of shared memory'."
)


@dataclass(frozen=True)
class SharedMemoryErrors:
    count: int
    last_at: datetime | None


# The times of the last failures kept; more says nothing new.
KEPT = 1000


class DatabaseProblems:
    def __init__(self) -> None:
        self._shared_memory: deque[datetime] = deque(maxlen=KEPT)

    def note_shared_memory(self, at: datetime | None = None) -> None:
        self._shared_memory.append(at or datetime.now(UTC))

    def shared_memory(self, since: datetime | None = None) -> SharedMemoryErrors:
        """The failures since `since` (when the database last started); None: all."""
        times = [t for t in self._shared_memory if since is None or t >= since]
        return SharedMemoryErrors(len(times), times[-1] if times else None)


def is_shared_memory_error(error: BaseException) -> bool:
    """Whether the database refused a query for want of shared memory. SQLAlchemy wraps the
    error of the driver (asyncpg) once or twice: the whole chain is looked at."""
    seen: BaseException | None = error
    for _ in range(8):  # a few links at most; never loops on a cycle
        if seen is None:
            break
        if getattr(seen, "sqlstate", None) in SHARED_MEMORY_SQLSTATES and "shared memory" in str(
            seen
        ):
            return True
        seen = seen.__cause__ or getattr(seen, "orig", None)
    return False


def watch(engine: AsyncEngine, problems: DatabaseProblems) -> None:
    """Notes the problems of every query on the engine: of requests and of background jobs."""

    @event.listens_for(engine.sync_engine, "handle_error")
    def note(context: ExceptionContext) -> None:
        if is_shared_memory_error(context.original_exception):
            problems.note_shared_memory()
            log.warning(SHARED_MEMORY_HINT)


async def database_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """A query refused for want of shared memory: a code the UI explains (it is the server's
    setting, and the same request most often works a moment later). Any other error of the
    database stays an error of the server, with its traceback in the log."""
    assert isinstance(exc, DBAPIError)
    if not is_shared_memory_error(exc):
        raise exc
    return JSONResponse(status_code=503, content={"code": "database_shared_memory", "params": {}})
