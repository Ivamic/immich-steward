# SPDX-License-Identifier: AGPL-3.0-or-later
"""The built web UI as the core serves it: what falls back to the page, and what is kept."""

from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from steward.app import SPAStaticFiles

KEPT = "public, max-age=31536000, immutable"


@pytest.fixture
def ui(tmp_path: Path) -> TestClient:
    code = tmp_path / "_app" / "immutable"
    code.mkdir(parents=True)
    (tmp_path / "index.html").write_text("<!doctype html>the page")
    (tmp_path / "_app" / "version.json").write_text('{"version":"1"}')
    (code / "page.abc.js").write_text("export {}")
    app = Starlette()
    app.mount("/", SPAStaticFiles(directory=tmp_path, html=True))
    return TestClient(app)


@pytest.mark.parametrize("path", ["/", "/map", "/photo/123"])
def test_the_page_is_asked_for_each_time(ui: TestClient, path: str) -> None:
    answer = ui.get(path)
    assert answer.status_code == 200
    assert "the page" in answer.text
    assert answer.headers["cache-control"] == "no-cache"
    again = ui.get(path, headers={"If-None-Match": answer.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"


def test_the_code_is_kept_and_the_version_is_not(ui: TestClient) -> None:
    assert ui.get("/_app/immutable/page.abc.js").headers["cache-control"] == KEPT
    assert ui.get("/_app/version.json").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/_app/immutable/page.old.js", "/api/nothing"])
def test_what_is_gone_is_not_the_page(ui: TestClient, path: str) -> None:
    assert ui.get(path).status_code == 404
