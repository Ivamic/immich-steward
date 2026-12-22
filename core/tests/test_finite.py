# SPDX-License-Identifier: AGPL-3.0-or-later
"""NaN and infinity never reach a JSON column: PostgreSQL would refuse the whole write."""

import asyncio
import json
import logging
import math
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import JSON, literal, select
from test_worker_api import enqueue, lease, photos, register

from steward.db import create_engine
from steward.finite import dumps, is_finite
from steward.models import AppSetting, Base

__all__ = ["photos"]  # a fixture, used by name

BROKEN = {"a": math.nan, "b": [1.5, math.inf, {"c": -math.inf}], "d": "NaN", "e": (2, 0.5)}
KEPT = {"a": None, "b": [1.5, None, {"c": None}], "d": "NaN", "e": [2, 0.5]}

JSON_COLUMNS = [
    pytest.param(column.type, id=f"{table.name}.{column.name}")
    for table in Base.metadata.sorted_tables
    for column in table.columns
    if isinstance(column.type, JSON)
]


def test_numbers_json_cannot_hold_become_null(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert json.loads(dumps(BROKEN)) == KEPT
    assert "NaN or infinity" in caplog.text


def test_ordinary_values_are_written_as_they_are(caplog: pytest.LogCaptureFixture) -> None:
    value = {"a": [1, 2.5, None, True], "b": {"c": "é"}}
    assert is_finite(value)
    assert dumps(value) == json.dumps(value)
    assert not caplog.records


def test_the_models_have_json_columns() -> None:
    assert len(JSON_COLUMNS) > 10


@pytest.mark.parametrize("type_", JSON_COLUMNS)
def test_every_json_column_takes_them_as_null(database: str, type_: JSON) -> None:
    async def written() -> Any:
        engine = create_engine(database)
        try:
            async with engine.connect() as conn:
                return await conn.scalar(select(literal(BROKEN, type_)))
        finally:
            await engine.dispose()

    assert asyncio.run(written()) == KEPT


def test_a_row_with_them_is_kept(photos: TestClient) -> None:
    async def go() -> Any:
        async with photos.app.state.sessionmaker() as db:  # type: ignore[attr-defined]
            db.add(AppSetting(key="broken", value=BROKEN))
            await db.commit()
        async with photos.app.state.sessionmaker() as db:  # type: ignore[attr-defined]
            return await db.scalar(select(AppSetting.value).where(AppSetting.key == "broken"))

    assert photos.portal.call(go) == KEPT  # type: ignore[union-attr]


PLACE = {"latitude": 1, "longitude": 1, "score": 0.5}
PAIR = {"other": "x", "matches": 1, "inliers": 1}
FOUND = {"class": 0, "confidence": 0.5, "box": [0, 0, 1, 1]}


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize(
    "part",
    [
        lambda x: {"candidates": [PLACE | {"radius_m": x}]},
        lambda x: {"candidates": [PLACE | {"evidence": {"points": [{"distance": x}]}}]},
        lambda x: {"candidates": [PLACE | {"score": x}]},
        lambda x: {"pairs": [PAIR | {"lines": [[0, 0, x, 0]]}]},
        lambda x: {"pairs": [PAIR | {"offset": x}]},
        lambda x: {"orientation": {"probs": [x, 0, 0, 0]}},
        lambda x: {
            "objects": {"groups": {}, "found": [FOUND | {"box": [0, 0, x, 1]}], "labels": ""}
        },
        lambda x: {
            "objects": {"groups": {"person": {"count": 1, "cover": x}}, "found": [], "labels": ""}
        },
    ],
    ids=["radius", "evidence", "score", "lines", "offset", "probs", "box", "cover"],
)
def test_a_worker_cannot_send_them(photos: TestClient, part: Any, number: float) -> None:
    enqueue(photos)
    worker = register(photos)
    url = f"/api/worker/jobs/{lease(photos, worker).json()['job_id']}/result"
    headers = worker | {"Content-Type": "application/json"}

    def send(value: float) -> int:
        body = {"module_version": "1", "candidates": []} | part(value)
        return photos.post(url, content=json.dumps(body), headers=headers).status_code

    assert send(number) == 422
    assert send(0.5) == 204  # the same with a number is taken
