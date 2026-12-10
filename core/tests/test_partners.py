# SPDX-License-Identifier: AGPL-3.0-or-later
"""Photos of partners as suggestions (D-269): read, never changed."""

import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from conftest import FakeImmich, sync
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_details_runs import worker_on
from test_similar_search import QUERY, evidence_files, library, similar  # noqa: F401
from test_worker_api import db_call, lease

from steward import worker_queue
from steward.immich.compat import ALBUM_PERMISSIONS, REQUIRED_PERMISSIONS
from steward.models import Account, Asset, Embedding, ModuleRun

Library = dict[str, str]
LISBON = {"latitude": 38.7223, "longitude": -9.1393}


@pytest.fixture
def partner(fake_immich: FakeImmich) -> UUID:
    """The Immich user who shares their photos with the signed-in one, allowed to be asked."""
    fake_immich.permissions = sorted({*REQUIRED_PERMISSIONS, "partner.read"})
    user_id = uuid.uuid4()
    fake_immich.partners = [{"id": str(user_id), "name": "Alex", "email": "alex@example.com"}]
    return user_id


def add_photo(
    client: TestClient,
    fake: FakeImmich,
    owner: UUID,
    name: str,
    *,
    taken: str = "2024-05-01T12:30:00",
    visibility: str = "timeline",
    trashed: bool = False,
    vector: list[float] | None = None,
) -> str:
    """A photo with a location of the user `owner` (an account of the app, made if needed), as
    their own sync and worker left it; Immich shows its thumbnail to their partners."""
    immich_id = fake.add_asset(ownerId=str(owner), taken=taken, originalFileName=name)

    async def work(db: Any) -> str:
        account = await db.scalar(select_account(owner))
        if account is None:
            account = Account(
                immich_user_id=owner, name="Alex", email="alex@example.com", api_key_encrypted="x"
            )
            db.add(account)
            await db.flush()
        at = datetime.fromisoformat(taken).replace(tzinfo=UTC)
        asset = Asset(
            account_id=account.id,
            immich_id=UUID(immich_id),
            type="IMAGE",
            visibility=visibility,
            is_trashed=trashed,
            original_file_name=name,
            file_created_at=at,
            local_taken_at=at.replace(tzinfo=None),
            latitude=LISBON["latitude"],
            longitude=LISBON["longitude"],
            immich_updated_at=at,
            synced_at=at,
        )
        db.add(asset)
        await db.flush()
        run = ModuleRun(asset_id=asset.id, module_id="similar", status="done")
        db.add(run)
        await db.flush()
        db.add(
            Embedding(
                run_id=run.id,
                asset_id=asset.id,
                account_id=account.id,
                module_id="similar",
                module_version="1",
                region=False,
                located=True,
                vector=vector or QUERY,
            )
        )
        await db.commit()
        return str(asset.id)

    result: str = db_call(client, work)
    return result


def select_account(immich_user_id: UUID) -> Any:
    return select(Account).where(Account.immich_user_id == immich_user_id)


def similar_files(client: TestClient, photo: str) -> dict[str, str | None]:
    """File name -> whose partner's photo it is, of the similar photos suggested."""
    return {
        neighbor["file_name"]: neighbor["partner"]
        for candidate in similar(client, photo)["candidates"]
        for neighbor in candidate["evidence"]["neighbors"]
    }


def partners_list(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/partners")
    assert response.status_code == 200
    result: dict[str, Any] = response.json()
    return result


def test_without_the_permission_no_partner_is_used(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
) -> None:
    owner = uuid.uuid4()
    fake_immich.partners = [{"id": str(owner), "name": "Alex", "email": "alex@example.com"}]
    add_photo(signed_in, fake_immich, owner, "theirs.jpg")

    assert partners_list(signed_in) == {
        "allowed": False,
        "permission": "partner.read",
        "partners": [],
    }
    assert "theirs.jpg" not in similar_files(signed_in, library["query.jpg"])


def test_the_photos_a_partner_shares_are_suggestions_marked_as_theirs(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    add_photo(signed_in, fake_immich, partner, "archived.jpg", visibility="archive")
    add_photo(signed_in, fake_immich, partner, "trashed.jpg", trashed=True)
    add_photo(signed_in, fake_immich, partner, "locked.jpg", visibility="locked")
    stranger = uuid.uuid4()
    add_photo(signed_in, fake_immich, stranger, "strangers.jpg")
    # Someone who shares but never signed in to the app: nothing of theirs is known.
    fake_immich.partners.append({"id": str(uuid.uuid4()), "name": None, "email": "sam@x"})

    listed = partners_list(signed_in)
    assert listed["allowed"] is True
    assert [(p["name"], p["used"], p["account_id"] is not None) for p in listed["partners"]] == [
        ("Alex", True, True),
        ("sam@x", False, False),
    ]
    found = similar_files(signed_in, library["query.jpg"])
    assert found["theirs.jpg"] == "Alex"
    assert found["kotor.jpg"] is None
    # Only what Immich shows the partner's partners; and nobody else's.
    for hidden in ("archived.jpg", "trashed.jpg", "locked.jpg", "strangers.jpg"):
        assert hidden not in found


def test_a_partner_left_out_or_no_longer_sharing_is_not_searched(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    account_id = partners_list(signed_in)["partners"][0]["account_id"]

    assert signed_in.put(f"/api/partners/{account_id}", json={"used": False}).status_code == 204
    assert "theirs.jpg" not in similar_files(signed_in, library["query.jpg"])
    # The choice stays when Immich is asked again.
    assert partners_list(signed_in)["partners"][0]["used"] is False
    assert signed_in.put(f"/api/partners/{account_id}", json={"used": True}).status_code == 204
    assert "theirs.jpg" in similar_files(signed_in, library["query.jpg"])

    # Stopped sharing: gone at the next sync.
    fake_immich.partners = []
    sync(signed_in)
    assert "theirs.jpg" not in similar_files(signed_in, library["query.jpg"])
    missing = signed_in.put(f"/api/partners/{account_id}", json={"used": True})
    assert missing.status_code == 404


def test_the_sync_asks_who_shares(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    assert "theirs.jpg" not in similar_files(signed_in, library["query.jpg"])

    sync(signed_in)
    assert "theirs.jpg" in similar_files(signed_in, library["query.jpg"])


def test_nearby_in_time_takes_the_partners_photos(
    signed_in: TestClient, fake_immich: FakeImmich, partner: UUID
) -> None:
    fake_immich.add_asset(taken="2024-05-01T12:00:00", originalFileName="mine.jpg")
    sync(signed_in)
    add_photo(signed_in, fake_immich, partner, "theirs.jpg", taken="2024-05-01T12:10:00")
    partners_list(signed_in)
    items = signed_in.get("/api/assets", params={"month": "2024-05"}).json()
    mine = next(item["id"] for item in items if item["file_name"] == "mine.jpg")

    modules = signed_in.get(f"/api/assets/{mine}/suggestions").json()
    block = next(m for m in modules if m["module"] == "time_neighbors")
    assert [(p["file_name"], p["partner"]) for p in block["track"]] == [("theirs.jpg", "Alex")]
    neighbor = block["candidates"][0]["evidence"]["neighbors"][0]
    assert neighbor["partner"] == "Alex"

    # Left out for this photo: they only added noise to it.
    params = {"without_partners": "true"}
    modules = signed_in.get(f"/api/assets/{mine}/suggestions", params=params).json()
    block = next(m for m in modules if m["module"] == "time_neighbors")
    assert (block["track"], block["candidates"]) == ([], [])


def test_the_preview_of_a_partners_photo_is_shown_and_nobody_elses(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    theirs = add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    strangers = add_photo(signed_in, fake_immich, uuid.uuid4(), "strangers.jpg")
    partners_list(signed_in)

    assert signed_in.get(f"/api/assets/{theirs}/thumbnail").status_code == 200
    assert signed_in.get(f"/api/assets/{strangers}/thumbnail").status_code == 404
    # The masks too, laid over the partner's photo in the window of the shared details: this one
    # has none yet, the stranger's is not there at all.
    theirs_mask = signed_in.get(f"/api/assets/{theirs}/mask.png")
    strangers_mask = signed_in.get(f"/api/assets/{strangers}/mask.png")
    assert (theirs_mask.status_code, theirs_mask.json()["code"]) == (404, "objects_not_found")
    assert (strangers_mask.status_code, strangers_mask.json()["code"]) == (404, "asset_not_found")


def test_a_partners_photo_opens_only_to_look_at(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    theirs = add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    strangers = add_photo(signed_in, fake_immich, uuid.uuid4(), "strangers.jpg")
    partners_list(signed_in)

    card = signed_in.get(f"/api/assets/{theirs}")
    assert card.status_code == 200
    shown = card.json()
    assert (shown["file_name"], shown["partner"]) == ("theirs.jpg", "Alex")
    # What the partner did with it is theirs: no albums, history or gallery around it.
    assert (shown["albums"], shown["location_history"], shown["can_undo"]) == ([], [], False)
    assert (shown["previous_id"], shown["next_id"]) == (None, None)
    # No suggestions for it: nothing of it is the account's to change.
    assert signed_in.get(f"/api/assets/{theirs}/suggestions").status_code == 404
    assert signed_in.get(f"/api/assets/{strangers}").status_code == 404
    # The account's own photos say nothing of a partner.
    assert signed_in.get(f"/api/assets/{library['query.jpg']}").json()["partner"] is None


def test_the_partners_photos_can_be_left_out_for_one_photo(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    partners_list(signed_in)
    query = library["query.jpg"]
    assert "theirs.jpg" in similar_files(signed_in, query)

    params = {"without_partners": "true"}
    modules = signed_in.get(f"/api/assets/{query}/suggestions", params=params).json()
    block = next(m for m in modules if m["key"] == "similar")
    files = {n["file_name"] for c in block["candidates"] for n in c["evidence"]["neighbors"]}
    assert files and "theirs.jpg" not in files


def test_a_partners_photo_is_never_changed(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    fake_immich.permissions = sorted({*fake_immich.permissions, *ALBUM_PERMISSIONS.values()})
    theirs = add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    partners_list(signed_in)

    point = {"latitude": 1.5, "longitude": 2.5}
    assert signed_in.put(f"/api/assets/{theirs}/location", json=point).status_code == 404
    assert signed_in.post(f"/api/assets/{theirs}/rotate", json={"turn": 90}).status_code == 404
    album = signed_in.post("/api/albums", json={"name": "Trip"}).json()["album"]
    added = signed_in.put(f"/api/albums/{album['id']}/assets", json={"ids": [theirs]})
    assert added.json()["added"] == []
    assert fake_immich.album_assets.get(album["immich_id"], []) == []

    # Among many: theirs left out, and said so.
    mine = library["query.jpg"]
    body = {"ids": [mine, theirs], **point, "overwrite": True}
    written = signed_in.post("/api/selection/location", json=body).json()
    assert (written["written"], written["skipped_partner"]) == (1, 1)

    async def where(db: Any) -> tuple[float, float]:
        asset = await db.get(Asset, UUID(theirs))
        return (asset.latitude, asset.longitude)

    assert db_call(signed_in, where) == (LISBON["latitude"], LISBON["longitude"])


def test_the_worker_gets_the_partners_photo_a_comparison_names(
    signed_in: TestClient,
    fake_immich: FakeImmich,
    library: Library,  # noqa: F811
    partner: UUID,
) -> None:
    theirs = add_photo(signed_in, fake_immich, partner, "theirs.jpg")
    strangers = add_photo(signed_in, fake_immich, uuid.uuid4(), "strangers.jpg")
    partners_list(signed_in)

    async def enqueue(db: Any) -> None:
        photo = await db.get(Asset, UUID(library["query.jpg"]))
        await worker_queue.enqueue_pairs(
            db,
            photo,
            "details",
            [UUID(theirs), UUID(strangers)],
            priority=worker_queue.PRIORITY_USER,
        )

    db_call(signed_in, enqueue)
    worker = worker_on(signed_in, "cuda")
    job = lease(signed_in, worker, ["details"]).json()
    url = f"/api/worker/jobs/{job['job_id']}/image"
    assert theirs in job["fingerprints"]

    # Read with the user's own key, which Immich lets see what partners share (D-269).
    assert signed_in.get(url, params={"other": theirs}, headers=worker).status_code == 200
    refused = signed_in.get(url, params={"other": strangers}, headers=worker)
    assert (refused.status_code, refused.json()["code"]) == (404, "other_unavailable")
