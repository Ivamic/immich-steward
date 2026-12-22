# SPDX-License-Identifier: AGPL-3.0-or-later
"""Database engine and connectivity checks."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from steward.finite import dumps

CONNECT_TIMEOUT_S = 3


def create_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        json_serializer=dumps,
        # No JIT: the queries of the gallery are many small lookups by index, and compiling
        # the long expressions of the filters (the clock shifts, D-319) took seconds where the
        # query itself took milliseconds.
        connect_args={"timeout": CONNECT_TIMEOUT_S, "server_settings": {"jit": "off"}},
    )


@dataclass(frozen=True)
class DatabaseStatus:
    ok: bool
    server_version: str | None = None
    pgvector_version: str | None = None
    error: str | None = None
    # When the database server last started: a problem noted before it was fixed by the restart.
    started_at: datetime | None = None
    # The indexes were built by other rules of sorting text than the system has now
    # (`steward.collation`): the core rebuilds them when it starts.
    collation_changed: bool = False


async def check_database(engine: AsyncEngine) -> DatabaseStatus:
    try:
        async with engine.connect() as conn:
            server_version = await conn.scalar(text("SHOW server_version"))
            pgvector_version = await conn.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            )
            started_at = await conn.scalar(text("SELECT pg_postmaster_start_time()"))
            # PostgreSQL 15 and later keep the version of the collation.
            collation = (
                (
                    await conn.execute(
                        text(
                            "SELECT datcollversion, pg_database_collation_actual_version(oid) "
                            "FROM pg_database WHERE datname = current_database()"
                        )
                    )
                ).one()
                if int(await conn.scalar(text("SHOW server_version_num")) or 0) >= 150000
                else (None, None)
            )
    except Exception as exc:
        return DatabaseStatus(ok=False, error=type(exc).__name__)
    return DatabaseStatus(
        ok=True,
        server_version=server_version,
        pgvector_version=pgvector_version,
        started_at=started_at,
        collation_changed=bool(collation[0] and collation[1] and collation[0] != collation[1]),
    )
