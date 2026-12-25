"""A map zoomed wider than the window grows to the right only.

What a scaled element has left of its zone cannot be scrolled to: from
its middle, the west of the overland map (and a player there) was out
of reach.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MAP_JS = (Path(__file__).resolve().parents[3]
          / "nhc" / "web" / "static" / "js" / "map.js")

SCRIPT = """
const fs = require("fs");
const [width, scale] = [1000, %s];
const el = {offsetWidth: width, style: {}};
globalThis.window = {addEventListener() {}};
globalThis.document = {
  addEventListener() {},
  getElementById: id => id === "map-zone"
    ? {clientWidth: 1400, addEventListener() {}} : el,
};
const src = fs.readFileSync(%s, "utf8");
const GameMap = new Function(src + "; return GameMap;")();
GameMap._zoomSteps = [scale];
GameMap._applyScaleToContainer(%s, 0);
console.log(el.style.transformOrigin);
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize("view, scale, origin", [
    ("hex", 1.0, "center top"),
    ("flower", 0.5, "center top"),
    ("hex", 2.5, "0 0"),
    ("flower", 2.5, "0 0"),
    ("site", 0.5, "0 0"),
])
def test_zoom_origin(view: str, scale: float, origin: str) -> None:
    script = SCRIPT % (scale, json.dumps(str(MAP_JS)), json.dumps(view))
    out = subprocess.run(["node", "-e", script], capture_output=True,
                         text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == origin
