# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from conftest import ALEMBIC_INI
from sqlalchemy import column, insert, table, text
from sqlalchemy.ext.asyncio import AsyncSession

from steward.db import create_engine
from steward.models import Job, ModuleRun
from steward.worker_queue import MODULE_JOB


def _set_revision(database: str, revision: str) -> None:
    async def update() -> None:
        engine = create_engine(database)
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": revision})
        await engine.dispose()

    asyncio.run(update())


def test_database_of_a_newer_version_stops_with_a_clear_message(migrated_database: str) -> None:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", migrated_database)
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None
    _set_revision(migrated_database, "9999_from_the_future")
    try:
        with pytest.raises(SystemExit, match=r"newer version of Steward.*9999_from_the_future"):
            command.upgrade(config, "head")
    finally:
        _set_revision(migrated_database, head)


def test_jobs_whose_photo_is_gone_are_dropped_on_upgrade(database: str) -> None:
    """#37: the jobs left by earlier versions without their photo go at once."""
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", database)
    command.downgrade(config, "0042")

    async def add() -> None:
        engine = create_engine(database)
        async with AsyncSession(engine) as db:
            # Tables of the columns 0042 has: the models have newer ones, with their defaults.
            account_id, now = uuid.uuid4(), datetime.now(UTC)
            accounts = table(
                "account",
                *(column(name) for name in ("id", "immich_user_id", "name", "email")),
                *(column(name) for name in ("api_key_encrypted", "created_at", "last_login_at")),
            )
            await db.execute(
                insert(accounts).values(
                    id=account_id,
                    immich_user_id=uuid.uuid4(),
                    name="A",
                    email="a@example.com",
                    api_key_encrypted="x",
                    created_at=now,
                    last_login_at=now,
                )
            )
            taken = datetime(2024, 5, 1, tzinfo=UTC)
            asset_id = uuid.uuid4()
            assets = table(
                "asset",
                *(column(name) for name in ("id", "account_id", "immich_id", "type", "visibility")),
                *(column(name) for name in ("is_trashed", "original_file_name", "file_created_at")),
                *(column(name) for name in ("local_taken_at", "immich_updated_at", "synced_at")),
            )
            await db.execute(
                insert(assets).values(
                    id=asset_id,
                    account_id=account_id,
                    immich_id=uuid.uuid4(),
                    type="IMAGE",
                    visibility="timeline",
                    is_trashed=False,
                    original_file_name="a.jpg",
                    file_created_at=taken,
                    local_taken_at=taken.replace(tzinfo=None),
                    immich_updated_at=taken,
                    synced_at=taken,
                )
            )
            for module, status, with_run in [
                ("geoclip", "queued", True),  # kept: its photo is there
                ("objects", "queued", False),  # dropped
                ("details", "running", False),  # dropped
                ("similar", "done", False),  # kept: finished, like any done job
            ]:
                job = Job(
                    kind=MODULE_JOB,
                    account_id=account_id,
                    module_id=module,
                    status=status,
                    payload={"asset_id": str(asset_id)},
                )
                db.add(job)
                await db.flush()
                if with_run:
                    db.add(ModuleRun(asset_id=asset_id, module_id=module, job_id=job.id))
            await db.commit()
        await engine.dispose()

    async def left() -> list[str]:
        engine = create_engine(database)
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT module_id FROM job ORDER BY module_id"))
            modules = [row[0] for row in rows]
        await engine.dispose()
        return modules

    asyncio.run(add())
    command.upgrade(config, "head")
    assert asyncio.run(left()) == ["geoclip", "similar"]
