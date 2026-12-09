"""Consumer groups: which rule files a given agent actually loads.

Claude Code loads CLAUDE.md plus its transitive @imports; that set is one group.
Every other rule file (e.g. AGENTS.md with no import) is its own group.
Duplicates and "still present elsewhere" are only meaningful within a group.
"""
import os
from collections.abc import Callable
from pathlib import Path

from .refs import IMPORT

RULE_FILES = {"AGENTS.md", "CLAUDE.md"}
LOADED = "loaded"


def rule_files(files) -> list[str]:
    return sorted(f for f in files if Path(f).name in RULE_FILES)


def loaded_files(files, read: Callable[[str], str | None]) -> set[str]:
    """CLAUDE.md files plus everything they @import, transitively. `read` may return None.

    With no CLAUDE.md at all there is a single consumer, so every rule file counts as loaded."""
    todo = [f for f in files if Path(f).name == "CLAUDE.md"]
    if not todo:
        return set(files)
    seen: set[str] = set()
    while todo:
        f = todo.pop()
        if f in seen or (text := read(f)) is None:
            continue
        seen.add(f)
        todo.extend(_imports(f, text))
    return seen


def group_of(file: str, loaded: set[str]) -> str:
    return LOADED if file in loaded else file


def _imports(from_file: str, text: str) -> list[str]:
    out = []
    for ref in IMPORT.findall(text):
        if ref.startswith("~"):
            continue
        path = ref if ref.startswith("/") else os.path.normpath(os.path.join(os.path.dirname(from_file), ref))
        out.append(path.lstrip("./") or ref)
    return out
