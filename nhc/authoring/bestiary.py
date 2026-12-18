"""From the names a book uses to the creatures the game has.

An author may write NHC's id (``skeleton``), a name in any of the
game's languages (``esquelet``), or the BeB bestiary's own
(``gul (necròfag)``). A creature the game lacks is not an error: the
map and the book do not need it, and ``like:`` can name a stand-in.
"""

from __future__ import annotations

import functools
import importlib
import pkgutil
import re
import unicodedata

from nhc.entities.registry import EntityRegistry


def fold(word: str) -> str:
    """Lower case, no accents, words joined by one space."""
    plain = unicodedata.normalize("NFD", word.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


@functools.cache
def _names() -> dict[str, str]:
    """Folded name → creature id."""
    from nhc.i18n.manager import TranslationManager

    EntityRegistry.discover_all()
    known = set(EntityRegistry.list_creatures())
    names: dict[str, str] = {}
    # The bestiary's names, from the creature modules' own notes.
    import nhc.entities.creatures as package
    for info in pkgutil.iter_modules(package.__path__):
        module = importlib.import_module(f"{package.__name__}.{info.name}")
        match = re.search(r"BEB: ([^)\n]+)", module.__doc__ or "")
        if match and info.name in known:
            names.setdefault(fold(match[1]), info.name)
    for lang in ("ca", "en", "es"):
        manager = TranslationManager()
        manager.load(lang)
        for creature in sorted(known):
            name = manager.get(f"creature.{creature}.name")
            if name and "." not in name:
                names.setdefault(fold(name), creature)
    for creature in known:
        names[fold(creature)] = creature
    return names


def find_creature(word: str) -> str | None:
    """Creature id for a name, or ``None`` when the game has none."""
    key = fold(word)
    names = _names()
    if key in names:
        return names[key]
    # "gul (necròfag)" is filed under its first word or words.
    head = fold(word.split("(")[0])
    return names.get(head)
