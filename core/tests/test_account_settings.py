# SPDX-License-Identifier: AGPL-3.0-or-later
from fastapi.testclient import TestClient

DEFAULTS = {
    "gallery_tooltip": True,
    "video_sound": False,
    "groups_similarity": 0.47,
    "groups_core_neighbors": 3,
    "groups_mutual": True,
    "trash_auto": True,
    "trash_auto_marks": 3,
    "trash_auto_similarity": 0.5,
    "details_confirmed_from": 100,
    "details_masked_from": 80,
    "masks_enabled": True,
    "masks_groups": ["person", "animal"],
    "details_first": True,
    "details_candidates_auto": 20,
    "details_candidates_manual": 5,
    "street_shown": False,
    "nearby_shown": False,
    "nearby_radius_m": 250,
    "nearby_batch": 25,
    "ui_mode": "work",
    "ui_mode_chosen": False,
    "filter_folded_work": False,
    "filter_folded_view": True,
    "filter_sections": ["todo", "hints", "content"],
    "filter_sets": [],
    "gallery_tile_size": 3,
    "gallery_tile_shape": "square",
    "gallery_tile_fit": "cover",
    "check_repeats": 3,
}


def test_defaults_then_changed(signed_in: TestClient) -> None:
    assert signed_in.get("/api/settings").json() == DEFAULTS

    changed = signed_in.put("/api/settings", json={"gallery_tooltip": False})
    assert changed.json() == DEFAULTS | {"gallery_tooltip": False}
    assert signed_in.get("/api/settings").json() == DEFAULTS | {"gallery_tooltip": False}

    # A setting not given stays as it is.
    assert signed_in.put("/api/settings", json={}).json() == DEFAULTS | {"gallery_tooltip": False}
    both = {"gallery_tooltip": True, "video_sound": True}
    assert signed_in.put("/api/settings", json=both).json() == DEFAULTS | both


def test_the_mode_of_the_app(signed_in: TestClient) -> None:
    """Not chosen until the account saves one, even the default one (D-271)."""
    assert signed_in.get("/api/settings").json()["ui_mode_chosen"] is False
    chosen = signed_in.put("/api/settings", json={"ui_mode": "work"}).json()
    assert (chosen["ui_mode"], chosen["ui_mode_chosen"]) == ("work", True)
    assert signed_in.put("/api/settings", json={"ui_mode": "view"}).json()["ui_mode"] == "view"
    assert signed_in.get("/api/settings").json()["ui_mode"] == "view"
    assert signed_in.put("/api/settings", json={"ui_mode": "edit"}).status_code == 422


def test_the_filter_panel(signed_in: TestClient) -> None:
    """Folded in each mode, and its open sections (D-289)."""
    change = {"filter_folded_work": True, "filter_sections": ["sets", "service"]}
    assert signed_in.put("/api/settings", json=change).json() == DEFAULTS | change
    wrong = {"filter_sections": ["todo", "everything"]}
    assert signed_in.put("/api/settings", json=wrong).status_code == 422

    sets = [{"name": "Trips", "query": "?show=todo&people=without"}]
    assert signed_in.put("/api/settings", json={"filter_sets": sets}).json()["filter_sets"] == sets
    for bad in ({"name": "", "query": "?"}, {"name": "x", "query": "https://elsewhere"}):
        assert signed_in.put("/api/settings", json={"filter_sets": [bad]}).status_code == 422


def test_the_view_of_the_gallery(signed_in: TestClient) -> None:
    """The size, shape and fit of the tiles (D-301)."""
    change = {"gallery_tile_size": 0, "gallery_tile_shape": "4:3", "gallery_tile_fit": "contain"}
    assert signed_in.put("/api/settings", json=change).json() == DEFAULTS | change
    assert signed_in.get("/api/settings").json() == DEFAULTS | change
    for bad in (
        {"gallery_tile_size": 5},
        {"gallery_tile_size": -1},
        {"gallery_tile_shape": "16:9"},
        {"gallery_tile_fit": "stretch"},
    ):
        assert signed_in.put("/api/settings", json=bad).status_code == 422


def test_signed_out_gets_nothing(client: TestClient) -> None:
    assert client.get("/api/settings").status_code == 401
