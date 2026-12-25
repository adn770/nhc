"""The fog of a floor has a texture, and it tells nothing."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[3] / "nhc" / "web"
FOG = (WEB / "static/js/fog_texture.js").read_text(encoding="utf-8")
MAP = (WEB / "static/js/map.js").read_text(encoding="utf-8")


def _body(name: str) -> str:
    found = re.search(rf"\n  {name}\([^)]*\) {{\n(.*?)\n  }},", MAP, re.S)
    assert found, name
    return found.group(1)


def test_the_page_loads_the_texture_before_the_map():
    html = (WEB / "templates/index.html").read_text(encoding="utf-8")
    assert 0 < html.index("fog_texture.js") < html.index("js/map.js")


def test_the_smoke_is_only_on_what_nobody_has_seen():
    """What is seen, or was, is cut out of the smoke and stays clear."""
    body = _body("drawFog")
    black = body.index("ctx.fillRect(0, 0, this.mapW, this.mapH);")
    smoke = body.index("FogTexture.lay(ctx, this.mapW, this.mapH);")
    assert black < smoke < body.index('"destination-out"')
    assert smoke < body.index("ctx.clearRect(px, py, cs, cs);")


def test_the_smoke_is_the_same_every_time():
    assert "Math.random" not in FOG
    # Drawn once, and not at every turn.
    assert "if (this._tile) return this._tile;" in FOG
