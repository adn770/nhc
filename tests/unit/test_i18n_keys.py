"""Every text the code asks for exists, in every language."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from nhc.i18n.manager import LOCALES_DIR

LANGUAGES = ("en", "ca", "es")
SOURCE = Path(__file__).resolve().parents[2] / "nhc"
_KEY = re.compile(r"""\bt\(\s*["']([a-z_]+(?:\.[a-z0-9_]+)+)["']""")


def _keys_in_use() -> dict[str, str]:
    found = {}
    for path in SOURCE.rglob("*.py"):
        if path.parent.name == "i18n":
            continue            # its docstring has examples
        for key in _KEY.findall(path.read_text(encoding="utf-8")):
            found.setdefault(key, path.name)
    return found


def _has(data: object, key: str) -> bool:
    for part in key.split("."):
        if not isinstance(data, dict) or part not in data:
            return False
        data = data[part]
    return isinstance(data, str)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_key_in_use_has_a_text(lang):
    data = yaml.safe_load(
        (LOCALES_DIR / f"{lang}.yaml").read_text(encoding="utf-8"))
    keys = _keys_in_use()
    assert len(keys) > 100
    assert not {k: f for k, f in keys.items() if not _has(data, k)}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_no_section_is_written_twice(lang):
    """YAML keeps the last of two equal keys and forgets the first."""
    twice = []

    class Strict(yaml.SafeLoader):
        pass

    def mapping(loader, node):
        names = [k.value for k, _ in node.value]
        twice.extend((n, node.start_mark.line) for n in set(names)
                     if names.count(n) > 1)
        return yaml.SafeLoader.construct_mapping(loader, node, deep=True)

    Strict.add_constructor("tag:yaml.org,2002:map", mapping)
    text = (LOCALES_DIR / f"{lang}.yaml").read_text(encoding="utf-8")
    yaml.load(text, Strict)     # noqa: S506 (a SafeLoader)
    assert not twice
