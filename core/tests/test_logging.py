# SPDX-License-Identifier: AGPL-3.0-or-later
"""The messages of the app itself reach the log of the core (0.15.2)."""

import logging
from collections.abc import Iterator

import pytest

from steward.app import configure_logging


@pytest.fixture
def app_logger() -> Iterator[logging.Logger]:
    logger = logging.getLogger("steward")
    kept = (logger.level, list(logger.handlers), logger.propagate)
    yield logger
    logger.setLevel(kept[0])
    logger.handlers[:] = kept[1]
    logger.propagate = kept[2]


def test_info_of_the_app_is_written_once(
    app_logger: logging.Logger, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("info")
    configure_logging("info")  # e.g. the app made twice: still one handler

    logging.getLogger("steward.jobs").info("queued %d photos for %s", 3, "details")
    logging.getLogger("steward.jobs").debug("not at info")

    written = capsys.readouterr().err
    assert written.count("steward.jobs: queued 3 photos for details") == 1
    assert "not at info" not in written


def test_the_level_follows_the_setting(
    app_logger: logging.Logger, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("warning")

    logging.getLogger("steward.sync").info("hidden")
    logging.getLogger("steward.sync").warning("shown")

    written = capsys.readouterr().err
    assert "hidden" not in written
    assert "steward.sync: shown" in written
