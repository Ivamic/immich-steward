# SPDX-License-Identifier: AGPL-3.0-or-later
"""Password sign-in, API keys and the locked folder against a real Immich server.

Run only when STEWARD_TEST_IMMICH_URL, STEWARD_TEST_IMMICH_EMAIL, _PASSWORD and _PIN point to
a test account whose PIN code is set. Makes one API key and deletes it again; opens and closes
the locked folder of the session it signs in with, and signs that session out.
"""

import asyncio
import os

import pytest

from steward.immich import ImmichClient

URL = os.environ.get("STEWARD_TEST_IMMICH_URL")
EMAIL = os.environ.get("STEWARD_TEST_IMMICH_EMAIL")
PASSWORD = os.environ.get("STEWARD_TEST_IMMICH_PASSWORD")
PIN = os.environ.get("STEWARD_TEST_IMMICH_PIN")

pytestmark = pytest.mark.skipif(
    not (URL and EMAIL and PASSWORD and PIN),
    reason="STEWARD_TEST_IMMICH_URL / _EMAIL / _PASSWORD / _PIN are not set",
)

KEY_NAME = "immich-steward live test"


def test_a_key_gets_more_permissions_and_keeps_its_secret() -> None:
    """What signing in by password does to a key the app made (D-234): Immich 4 only documents
    PATCH for it, Immich 3 takes it too."""

    async def run() -> None:
        assert URL and EMAIL and PASSWORD
        async with ImmichClient(URL) as client:
            token = (await client.login(EMAIL, PASSWORD)).access_token
            try:
                secret = await client.create_api_key(token, KEY_NAME, ["asset.read"])
                key = next(k for k in await client.api_keys(token) if k.name == KEY_NAME)
                try:
                    wanted = ["asset.read", "asset.view"]
                    await client.update_api_key(token, key.id, KEY_NAME, wanted)
                    async with ImmichClient(URL, secret) as with_key:
                        granted = (await with_key.api_key_info()).permissions
                    assert sorted(granted) == wanted
                finally:
                    await client.delete_api_key(token, key.id)
                assert all(k.id != key.id for k in await client.api_keys(token))
            finally:
                await client.logout(token)

    asyncio.run(run())


def test_the_locked_folder_opens_and_closes() -> None:
    async def run() -> None:
        assert URL and EMAIL and PASSWORD and PIN
        async with ImmichClient(URL) as client:
            token = (await client.login(EMAIL, PASSWORD)).access_token
        async with ImmichClient(URL, session_token=token) as session:
            try:
                status = await session.auth_status()
                assert status.pin_code and not status.is_elevated
                await session.unlock_session(PIN)
                opened = await session.auth_status()
                assert opened.is_elevated and opened.pin_expires_at is not None
                await session.lock_session()
                assert not (await session.auth_status()).is_elevated
            finally:
                await session.logout_session()

    asyncio.run(run())
