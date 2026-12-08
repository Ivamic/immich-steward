# SPDX-License-Identifier: AGPL-3.0-or-later
"""Downloading the chosen photos, opening one in Immich, the moving part of a Live Photo (D-311)."""

import uuid

import pytest
from conftest import FAKE_IMMICH_URL, FakeImmich, archive_bytes, sync, video_bytes
from fastapi.testclient import TestClient


@pytest.fixture
def library(signed_in: TestClient, fake_immich: FakeImmich) -> dict[str, tuple[str, str]]:
    """File name -> (id in the app, id in Immich)."""
    motion = fake_immich.add_asset(
        taken="2024-05-01T09:00:00", originalFileName="live.mov", type="VIDEO", visibility="hidden"
    )
    ids = {
        "Été à Kraków.jpg": fake_immich.add_asset(
            taken="2024-05-01T10:00:00", originalFileName="Été à Kraków.jpg"
        ),
        "second.jpg": fake_immich.add_asset(
            taken="2024-05-01T11:00:00", originalFileName="second.jpg"
        ),
        "live.heic": fake_immich.add_asset(
            taken="2024-05-01T09:00:00", originalFileName="live.heic", livePhotoVideoId=motion
        ),
    }
    fake_immich.originals[ids["second.jpg"]] = b"the second original"
    sync(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    local = {item["file_name"]: item["id"] for item in items}
    return {name: (local[name], immich_id) for name, immich_id in ids.items()} | {
        "motion": ("", motion)
    }


def test_downloading_is_allowed_with_the_permission(
    signed_in: TestClient, fake_immich: FakeImmich
) -> None:
    fake_immich.permissions = [*fake_immich.permissions, "asset.download"]
    assert signed_in.get("/api/downloads/allowed").json() == {
        "allowed": True,
        "permission": "asset.download",
    }
    fake_immich.permissions = [p for p in fake_immich.permissions if p != "asset.download"]
    assert signed_in.get("/api/downloads/allowed").json()["allowed"] is False


def test_one_photo_comes_as_its_original_under_its_name(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, tuple[str, str]]
) -> None:
    fake_immich.permissions = [*fake_immich.permissions, "asset.download"]
    local_id, _ = library["second.jpg"]
    response = signed_in.get(f"/api/downloads/original/{local_id}")

    assert response.status_code == 200
    assert response.content == b"the second original"
    assert response.headers["content-disposition"] == (
        "attachment; filename=\"second.jpg\"; filename*=UTF-8''second.jpg"
    )

    # Any letters of the name.
    local_id, _ = library["Été à Kraków.jpg"]
    disposition = signed_in.get(f"/api/downloads/original/{local_id}").headers[
        "content-disposition"
    ]
    assert "filename*=UTF-8''%C3%89t%C3%A9%20%C3%A0%20Krak%C3%B3w.jpg" in disposition


def test_several_come_as_one_archive_from_a_ticket(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, tuple[str, str]]
) -> None:
    fake_immich.permissions = [*fake_immich.permissions, "asset.download"]
    chosen = [library["second.jpg"], library["Été à Kraków.jpg"]]
    ticket = signed_in.post("/api/downloads", json={"ids": [local for local, _ in chosen]})
    assert ticket.status_code == 200

    response = signed_in.get(ticket.json()["url"])
    assert response.status_code == 200
    assert response.content == archive_bytes([immich for _, immich in chosen])
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"].startswith('attachment; filename="photos-')
    assert fake_immich.archive_requests == [[immich for _, immich in chosen]]


def test_without_the_permission_the_download_says_which_is_missing(
    signed_in: TestClient, fake_immich: FakeImmich, library: dict[str, tuple[str, str]]
) -> None:
    local_id, _ = library["second.jpg"]
    response = signed_in.get(f"/api/downloads/original/{local_id}")
    assert response.status_code == 403
    assert response.json()["code"] == "immich_missing_permissions"
    assert response.json()["params"]["permissions"] == ["asset.download"]

    ticket = signed_in.post("/api/downloads", json={"ids": [local_id]}).json()
    response = signed_in.get(ticket["url"])
    assert response.status_code == 403
    assert response.json()["params"]["permissions"] == ["asset.download"]


def test_an_unknown_photo_or_ticket_is_refused(
    signed_in: TestClient, library: dict[str, tuple[str, str]]
) -> None:
    local_id, _ = library["second.jpg"]
    response = signed_in.post("/api/downloads", json={"ids": [local_id, str(uuid.uuid4())]})
    assert response.status_code == 404
    assert signed_in.get("/api/downloads/no-such-ticket").status_code == 404
    assert signed_in.get(f"/api/downloads/original/{uuid.uuid4()}").status_code == 404


def test_a_photo_opens_in_immich(
    signed_in: TestClient, library: dict[str, tuple[str, str]]
) -> None:
    local_id, immich_id = library["second.jpg"]
    response = signed_in.get(f"/api/assets/{local_id}/in-immich", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == f"{FAKE_IMMICH_URL}/photos/{immich_id}"


def test_a_live_photo_plays_its_moving_part(
    signed_in: TestClient, library: dict[str, tuple[str, str]]
) -> None:
    local_id, _ = library["live.heic"]
    _, motion = library["motion"]
    response = signed_in.get(f"/api/assets/{local_id}/video")
    assert response.status_code == 200
    assert response.content == video_bytes(motion)

    # A still photo has nothing to play.
    still, _ = library["second.jpg"]
    assert signed_in.get(f"/api/assets/{still}/video").json()["code"] == "not_a_video"


def test_signed_out_gets_nothing(client: TestClient) -> None:
    assert client.get("/api/downloads/allowed").status_code == 401
    assert client.get(f"/api/downloads/original/{uuid.uuid4()}").status_code == 401
    assert client.post("/api/downloads", json={"ids": [str(uuid.uuid4())]}).status_code == 401
