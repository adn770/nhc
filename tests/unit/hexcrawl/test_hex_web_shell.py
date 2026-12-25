"""HTML shell for hex mode.

These tests cover the web-side plumbing that M-1.8 lands:

* the index template contains the hex canvas layers in the
  right z-order;
* the hex_map.js module is included;
* the maps are drawn by the renderer, with no pictures to serve.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from nhc.web.app import create_app
from nhc.web.config import WebConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _client(tmp_path):
    config = WebConfig(max_sessions=4, data_dir=tmp_path)
    app = create_app(config)
    app.config["TESTING"] = True
    return app.test_client(), app


# ---------------------------------------------------------------------------
# Canvas stack on the index template
# ---------------------------------------------------------------------------


_HEX_CANVAS_IDS = [
    "hex-base-canvas",
    "hex-fog-canvas",
    "hex-entity-canvas",
    "hex-debug-canvas",
]


def test_index_includes_hex_canvas_stack(tmp_path) -> None:
    c, _app = _client(tmp_path)
    resp = c.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    for canvas_id in _HEX_CANVAS_IDS:
        assert canvas_id in html, (
            f"missing hex canvas id {canvas_id!r} in index template"
        )


def test_index_hex_canvases_in_correct_z_order(tmp_path) -> None:
    c, _app = _client(tmp_path)
    html = c.get("/").get_data(as_text=True)
    # DOM order matters: base behind fog behind entities
    # behind debug.
    positions = [html.index(f'id="{cid}"') for cid in _HEX_CANVAS_IDS]
    assert positions == sorted(positions), (
        f"hex canvas elements out of order in HTML: {positions}"
    )


def test_index_includes_hex_map_js(tmp_path) -> None:
    c, _app = _client(tmp_path)
    html = c.get("/").get_data(as_text=True)
    assert "hex_map.js" in html


# ---------------------------------------------------------------------------
# The maps are drawn, not put together from pictures
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["hex_map.js", "hex_flower.js"])
def test_hex_maps_are_drawn_from_the_sheet(name: str) -> None:
    root = Path(__file__).resolve().parents[3]
    source = (root / "nhc/web/static/js" / name).read_text("utf-8")
    assert "draw(state.sheet, base," in source
    assert "draw(state.sheet, fog," in source
    assert ".png" not in source
    assert "new Image" not in source
