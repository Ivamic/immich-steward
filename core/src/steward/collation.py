# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rules by which the database sorts text (its collation), after the system under it changed.

The image of the database (`pgvector/pgvector:pg17`) is rebuilt on new versions of Debian, and a
`docker compose pull` brings the new one: its C library may sort some text otherwise than the one
the indexes were built with ("database ... has a collation version mismatch"). An index built by
the old rules may then miss rows. The core rebuilds, when it starts, the indexes that depend on
those rules (a few small ones: statuses, names; never the vector indexes) and records the new
version, so that nobody has to run REINDEX by hand. If it cannot (the user of the app does not own
the database), the Status page says what to run.
"""

import logging
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

log = logging.getLogger(__name__)

# The text of the docs section, for the log.
DOCS = "docs/troubleshooting.md, 'The database's collation version changed'"

# The indexes of this database whose order depends on the collation of the C library: by the
# default collation of the database or a named libc one; not "C" or "POSIX", which never change.
DEPENDENT_INDEXES = text(
    """
    SELECT DISTINCT format('%I.%I', n.nspname, ic.relname)
    FROM pg_index i
    JOIN pg_class ic ON ic.oid = i.indexrelid
    JOIN pg_namespace n ON n.oid = ic.relnamespace
    CROSS JOIN LATERAL unnest(i.indcollation::oid[]) AS used(coll)
    JOIN pg_collation co ON co.oid = used.coll
    WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND n.nspname NOT LIKE 'pg_toast%'
      AND co.collname NOT IN ('C', 'POSIX', 'ucs_basic')
      AND co.collprovider IN ('d', 'c')
    ORDER BY 1
    """
)


@dataclass(frozen=True)
class CollationVersions:
    # As recorded when the database was made or last refreshed; as the system gives it now.
    recorded: str | None
    actual: str | None

    @property
    def changed(self) -> bool:
        return bool(self.recorded and self.actual and self.recorded != self.actual)


async def versions(engine: AsyncEngine) -> CollationVersions:
    async with engine.connect() as conn:
        # PostgreSQL 15 and later keep the version of the collation.
        if int(await conn.scalar(text("SHOW server_version_num")) or 0) < 150000:
            return CollationVersions(None, None)
        row = (
            await conn.execute(
                text(
                    "SELECT datcollversion, pg_database_collation_actual_version(oid) "
                    "FROM pg_database WHERE datname = current_database()"
                )
            )
        ).one()
    return CollationVersions(row[0], row[1])


async def dependent_indexes(engine: AsyncEngine) -> list[str]:
    async with engine.connect() as conn:
        return list((await conn.scalars(DEPENDENT_INDEXES)).all())


async def refresh(engine: AsyncEngine) -> list[str] | None:
    """Rebuilds the indexes that depend on the collation and records its new version, when the
    system changed it; the indexes rebuilt, None when nothing had to be done."""
    found = await versions(engine)
    if not found.changed:
        return None
    indexes = await dependent_indexes(engine)
    log.warning(
        "the database sorts text by new rules (collation %s, the indexes were built with %s): "
        "rebuilding %d indexes that depend on them",
        found.actual,
        found.recorded,
        len(indexes),
    )
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        for index in indexes:
            await conn.execute(text(f"REINDEX INDEX {index}"))
        database = await conn.scalar(text("SELECT quote_ident(current_database())"))
        await conn.execute(text(f"ALTER DATABASE {database} REFRESH COLLATION VERSION"))
    log.warning("rebuilt the indexes; the database records collation %s now", found.actual)
    return indexes


async def refresh_on_start(engine: AsyncEngine) -> None:
    """`refresh`, as the core starts: a failure is told in the log and on the Status page, it
    does not stop the app. A database not reachable yet is the Status page's to tell."""
    try:
        if not (await versions(engine)).changed:
            return
    except Exception:
        return
    try:
        await refresh(engine)
    except Exception as exc:
        log.warning(
            "the database sorts text by new rules, and its indexes could not be rebuilt (%s); "
            "see %s",
            exc,
            DOCS,
        )
