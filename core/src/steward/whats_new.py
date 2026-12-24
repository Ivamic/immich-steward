# SPDX-License-Identifier: AGPL-3.0-or-later
"""What is new in each version, in a few short points in every language of the UI (D-339).

`whats-new.json` holds all the versions since 0.21, the newest first, so the file of the latest
release also tells about those skipped. It comes with the app, for what is new after an update,
and the update check (`steward.updates`) reads that of a newer release from GitHub. Installed
versions look for it at this very path: the file must not be moved.

Only plain text: what comes from GitHub is cut to size, and shown as text."""

import json
from dataclasses import asdict, dataclass
from functools import cache
from importlib import resources
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from steward.models import Account, AccountSetting

FILE = "whats-new.json"
PATH = f"core/src/steward/{FILE}"
# Far above what the file has: keeps an answer from outside bounded.
MAX_BYTES = 512 * 1024
MAX_VERSIONS = 50
MAX_ITEMS = 12
MAX_CHARS = 400
# The newest version whose news the account has seen, as a row of `account_setting`.
SEEN = "whats_new_seen"


@dataclass(frozen=True)
class VersionNews:
    version: str
    # Language -> points; English is always there.
    items: dict[str, list[str]]


def _points(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    texts = [" ".join(text.split())[:MAX_CHARS] for text in value if isinstance(text, str)]
    return [text for text in texts if text][:MAX_ITEMS]


def parse(content: bytes | str) -> list[VersionNews]:
    """The versions in the file; what does not fit the format is left out."""
    if len(content) > MAX_BYTES:
        return []
    try:
        data = json.loads(content)
    except (ValueError, RecursionError):
        return []
    return from_json(data.get("versions") if isinstance(data, dict) else None)


def from_json(versions: Any) -> list[VersionNews]:
    found = []
    for entry in versions if isinstance(versions, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("items"), dict):
            continue
        items = {str(lang)[:10]: _points(points) for lang, points in entry["items"].items()}
        items = {lang: points for lang, points in items.items() if points}
        if isinstance(entry.get("version"), str) and "en" in items:
            found.append(VersionNews(entry["version"][:40], items))
    return found[:MAX_VERSIONS]


def to_json(versions: list[VersionNews]) -> list[dict[str, Any]]:
    return [asdict(version) for version in versions]


@cache
def bundled() -> tuple[VersionNews, ...]:
    """The file that came with the app."""
    return tuple(parse(resources.files("steward").joinpath(FILE).read_bytes()))


def _release(version: str) -> tuple[int, ...]:
    """Without the stage: a release candidate has the news of its release already."""
    from steward.updates import version_key

    return version_key(version)[:3]


def installed(version: str) -> list[VersionNews]:
    """The news of the running version and those before it."""
    return [news for news in bundled() if _release(news.version) <= _release(version)]


async def seen(db: AsyncSession, account_id: Any) -> str | None:
    """None: the account is from before 0.21 and has seen nothing yet."""
    row = await db.get(AccountSetting, (account_id, SEEN))
    value = row.value.get("value") if row else None
    return value if isinstance(value, str) else None


def is_seen(news: VersionNews, seen_version: str | None) -> bool:
    return seen_version is not None and _release(news.version) <= _release(seen_version)


async def mark_seen(db: AsyncSession, account_id: Any, version: str) -> None:
    row = await db.get(AccountSetting, (account_id, SEEN))
    if row is None:
        db.add(AccountSetting(account_id=account_id, key=SEEN, value={"value": version}))
    else:
        row.value = {"value": version}
    await db.commit()


def start(account: Account, version: str) -> AccountSetting:
    """For a new account nothing is new."""
    return AccountSetting(account_id=account.id, key=SEEN, value={"value": version})
