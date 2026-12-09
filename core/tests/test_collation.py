# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rules of sorting text changed under the database (a new image of it): the core rebuilds the
indexes that depend on them and records the new version (`steward.collation`)."""

import asyncio
from collections.abc import Iterator

import pytest
from conftest import UNREACHABLE_DATABASE_URL, make_settings
from fastapi.testclient import TestClient
from sqlalchemy import text

from steward.app import create_app
from steward.collation import dependent_indexes, refresh, refresh_on_start, versions
from steward.db import create_engine


async def _set_recorded(database: str, version: str | None) -> None:
    engine = create_engine(database)
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(
            text("UPDATE pg_database SET datcollversion = :v WHERE datname = current_database()"),
            {"v": version},
        )
    await engine.dispose()


@pytest.fixture
def older_rules(database: str) -> Iterator[str]:
    """The database as after a new image: its indexes recorded under another version."""

    async def actual() -> str | None:
        engine = create_engine(database)
        try:
            return (await versions(engine)).actual
        finally:
            await engine.dispose()

    now = asyncio.run(actual())
    if not now:
        pytest.skip("the test database keeps no collation version (C locale)")
    asyncio.run(_set_recorded(database, "0.0-older"))
    yield database
    asyncio.run(_set_recorded(database, now))


def test_the_indexes_of_the_new_rules_are_rebuilt_once(older_rules: str) -> None:
    async def run() -> tuple[bool, list[str], list[str] | None, list[str] | None, bool]:
        engine = create_engine(older_rules)
        try:
            before = (await versions(engine)).changed
            dependent = await dependent_indexes(engine)
            first = await refresh(engine)
            second = await refresh(engine)
            after = (await versions(engine)).changed
            return before, dependent, first, second, after
        finally:
            await engine.dispose()

    before, dependent, first, second, after = asyncio.run(run())
    assert before is True
    # The indexes of text, not those of the vectors (they do not sort text, and are large).
    assert "public.ix_job_status" in dependent
    assert not any("embedding" in index for index in dependent)
    assert first == dependent
    assert second is None
    assert after is False


def test_the_status_page_is_told_until_they_are_rebuilt(older_rules: str) -> None:
    settings = make_settings(database_url=older_rules)
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").json()["database"]["collation_changed"] is True

    async def fix() -> None:
        engine = create_engine(older_rules)
        await refresh(engine)
        await engine.dispose()

    asyncio.run(fix())
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").json()["database"]["collation_changed"] is False


def test_the_core_rebuilds_them_when_it_starts(older_rules: str) -> None:
    async def run() -> bool:
        engine = create_engine(older_rules)
        try:
            await refresh_on_start(engine)
            return (await versions(engine)).changed
        finally:
            await engine.dispose()

    assert asyncio.run(run()) is False


def test_a_database_not_reachable_does_not_stop_the_start() -> None:
    async def run() -> None:
        engine = create_engine(UNREACHABLE_DATABASE_URL)
        try:
            await refresh_on_start(engine)
        finally:
            await engine.dispose()

    asyncio.run(run())
