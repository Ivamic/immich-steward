# SPDX-License-Identifier: AGPL-3.0-or-later
"""What is new, before and after an update (D-339)."""

import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from steward import __version__, updates, whats_new
from steward.models import AccountSetting
from steward.updates import is_newer, version_key

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = {path.stem for path in (ROOT / "frontend" / "messages").glob("*.json")}


def news(*versions: str) -> dict[str, Any]:
    return {"versions": [{"version": v, "items": {"en": [f"New in {v}"]}} for v in versions]}


def github(tag: str, file: httpx2.Response, asked: list[httpx2.Request]) -> httpx2.MockTransport:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.host == "api.github.com"  # nobody else learns of the server
        if request.url.path.endswith("/releases/latest"):
            url = f"https://github.com/Ivamic/immich-steward/releases/tag/{tag}"
            return httpx2.Response(200, json={"tag_name": tag, "html_url": url})
        asked.append(request)
        return file

    return httpx2.MockTransport(handler)


def test_the_file_is_complete() -> None:
    raw = json.loads((ROOT / whats_new.PATH).read_text(encoding="utf-8"))["versions"]
    assert whats_new.to_json(list(whats_new.bundled())) == raw  # nothing cut or left out
    versions = [entry["version"] for entry in raw]
    assert versions == sorted(set(versions), key=version_key, reverse=True)
    for entry in raw:
        assert set(entry["items"]) == LANGUAGES, entry["version"]
        assert len({len(points) for points in entry["items"].values()}) == 1, entry["version"]


def test_the_running_version_is_in_the_file() -> None:
    """Every release from 0.21 on, a fix too, says what is new in it."""
    running = version_key(__version__)[:3]
    if running >= (0, 21, 0):
        assert running in {version_key(n.version)[:3] for n in whats_new.bundled()}


def test_a_newer_release_tells_what_is_new(signed_in: TestClient) -> None:
    asked: list[httpx2.Request] = []
    # The versions skipped too, but not those had already.
    file = httpx2.Response(200, json=news("99.1.0", "99.0.0", "0.0.1"))
    signed_in.app.state.update_transport = github("v99.1.0", file, asked)  # type: ignore[attr-defined]

    checked = signed_in.post("/api/updates/check").json()

    assert [n["version"] for n in checked["news"]] == ["99.1.0", "99.0.0"]
    assert checked["news"][0] == {
        "version": "99.1.0",
        "items": {"en": ["New in 99.1.0"]},
        "seen": False,
    }
    assert asked[0].url.params["ref"] == "v99.1.0"
    assert signed_in.get("/api/updates").json() == checked
    # Read once for a release.
    assert signed_in.post("/api/updates/check").json()["news"] == checked["news"]
    assert len(asked) == 1


def test_nothing_is_read_without_a_newer_release(signed_in: TestClient) -> None:
    asked: list[httpx2.Request] = []
    transport = github(f"v{__version__}", httpx2.Response(500), asked)
    signed_in.app.state.update_transport = transport  # type: ignore[attr-defined]
    signed_in.post("/api/updates/check")
    assert asked == []


@pytest.mark.parametrize(
    "file",
    [
        httpx2.Response(404),
        httpx2.Response(200, text="<html>"),
        httpx2.Response(200, json=["versions"]),
        httpx2.Response(200, json={"versions": [{"version": "99.0.0", "items": {"de": ["x"]}}, 7]}),
        httpx2.Response(200, content=b" " * (whats_new.MAX_BYTES + 1)),
    ],
)
def test_without_the_file_the_release_is_offered(
    signed_in: TestClient, file: httpx2.Response
) -> None:
    signed_in.app.state.update_transport = github("v99.0.0", file, [])  # type: ignore[attr-defined]
    checked = signed_in.post("/api/updates/check").json()
    assert checked["news"] == []
    assert (checked["newer"], checked["error"]) == (True, None)


def test_text_from_outside_is_cut_to_size() -> None:
    long = {"version": "9.0.0", "items": {"en": ["a\n b" * 500, 5, " "] + ["x"] * 50}}
    [entry] = whats_new.parse(json.dumps({"versions": [long]}))
    assert len(entry.items["en"]) == whats_new.MAX_ITEMS
    assert len(entry.items["en"][0]) == whats_new.MAX_CHARS
    assert "\n" not in entry.items["en"][0]


def test_seen_once_after_an_update(signed_in: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def runs(version: str) -> list[tuple[str, bool]]:
        for module in ("steward.api.updates", "steward.updates"):
            monkeypatch.setattr(f"{module}.__version__", version)
        answer = signed_in.get("/api/updates").json()
        return [(n["version"], n["seen"]) for n in answer["installed_news"]]

    parsed = whats_new.parse(json.dumps(news("99.2.0", "99.1.0", "99.0.0")))
    monkeypatch.setattr(whats_new, "bundled", lambda: tuple(parsed))

    # A new account has nothing to catch up with; later versions are not told before their time.
    assert runs(__version__) == []
    # A release candidate has the news of its release, and once is enough.
    assert runs("99.0.0rc1") == [("99.0.0", False)]
    signed_in.post("/api/updates/seen")
    assert runs("99.0.0") == [("99.0.0", True)]
    assert runs("99.2.0") == [("99.2.0", False), ("99.1.0", False), ("99.0.0", True)]


def test_an_account_from_before_has_seen_nothing(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def forget() -> None:
        async with signed_in.app.state.sessionmaker() as db:  # type: ignore[attr-defined]
            await db.execute(delete(AccountSetting).where(AccountSetting.key == whats_new.SEEN))
            await db.commit()

    version = whats_new.bundled()[-1].version
    monkeypatch.setattr("steward.api.updates.__version__", version)
    monkeypatch.setattr("steward.auth.__version__", version)
    signed_in.portal.call(forget)  # type: ignore[union-attr]
    [entry] = signed_in.get("/api/updates").json()["installed_news"]
    assert (entry["version"], entry["seen"]) == (version, False)
    assert signed_in.post("/api/updates/seen").json()["installed_news"][0]["seen"] is True


def test_the_news_of_an_update_go_once_it_is_installed() -> None:
    state = updates.UpdateState(latest="99.0.0", news_for="99.0.0")
    state.news = whats_new.parse(json.dumps(news("99.0.0")))
    assert is_newer("99.0.0", __version__) and len(state.newer_news) == 1
    state.latest = __version__
    assert state.newer_news == []
