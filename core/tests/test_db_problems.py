# SPDX-License-Identifier: AGPL-3.0-or-later
"""The database running out of shared memory: a clear answer, a count on /api/health."""

from datetime import UTC, datetime, timedelta

from conftest import make_settings
from fastapi.testclient import TestClient
from sqlalchemy import text

from steward.app import create_app
from steward.db_problems import DatabaseProblems, is_shared_memory_error
from steward.deps import DbDep

# What PostgreSQL says when /dev/shm of its container is full (2026-12-09, a heavy gallery query).
SHM_MESSAGE = (
    'could not resize shared memory segment "/PostgreSQL.1171615006" to 2097152 bytes: '
    "No space left on device"
)


def raising(message: str, sqlstate: str) -> str:
    quoted = message.replace("'", "''")
    return f"DO $$ BEGIN RAISE EXCEPTION '{quoted}' USING ERRCODE = '{sqlstate}'; END $$"


def app_with_query(database: str, query: str) -> TestClient:
    app = create_app(make_settings(database_url=database))

    async def run(db: DbDep) -> dict[str, bool]:
        await db.execute(text(query))
        return {"ok": True}

    app.add_api_route("/api/test-query", run)
    return TestClient(app, raise_server_exceptions=False)


class DriverError(Exception):
    def __init__(self, message: str, sqlstate: str) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


def test_tells_the_shared_memory_from_other_errors() -> None:
    wrapped = RuntimeError("wrapped")
    wrapped.__cause__ = DriverError(SHM_MESSAGE, "53100")
    assert is_shared_memory_error(wrapped)
    assert is_shared_memory_error(DriverError("could not map shared memory segment", "53200"))
    # A real full disk is another problem; so is the shared memory word in another error.
    assert not is_shared_memory_error(DriverError("could not extend file", "53100"))
    assert not is_shared_memory_error(DriverError("shared memory", "42601"))
    assert not is_shared_memory_error(ValueError(SHM_MESSAGE))


def test_a_query_refused_for_shared_memory_is_explained_and_counted(database: str) -> None:
    with app_with_query(database, raising(SHM_MESSAGE, "53100")) as client:
        before = client.get("/api/health").json()["database"]
        response = client.get("/api/test-query")
        client.get("/api/test-query")
        after = client.get("/api/health").json()

    assert before["shared_memory_errors"] == 0
    assert before["shared_memory_last_at"] is None
    assert response.status_code == 503
    assert response.json() == {"code": "database_shared_memory", "params": {}}
    assert after["database"]["shared_memory_errors"] == 2
    assert after["database"]["shared_memory_last_at"]
    # The server works; the warning does not fail the Docker healthcheck.
    assert after["database"]["ok"] is True


def test_other_database_errors_stay_server_errors(database: str) -> None:
    with app_with_query(database, raising("something else", "53100")) as client:
        response = client.get("/api/test-query")
        health = client.get("/api/health").json()["database"]

    assert response.status_code == 500
    assert health["shared_memory_errors"] == 0


def test_only_failures_since_the_database_started_count() -> None:
    # The fix (a larger shm_size) restarts the database, not the core: the warning goes away.
    problems = DatabaseProblems()
    started = datetime(2026, 12, 9, 8, 0, tzinfo=UTC)
    problems.note_shared_memory(started - timedelta(minutes=5))
    assert problems.shared_memory(since=started).count == 0
    assert problems.shared_memory().count == 1

    problems.note_shared_memory(started + timedelta(minutes=1))
    after = problems.shared_memory(since=started)
    assert after.count == 1
    assert after.last_at == started + timedelta(minutes=1)
