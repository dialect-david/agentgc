"""Pure checks over units. Every verdict is something the filesystem or git can verify."""
from dataclasses import dataclass

import re

from .groups import group_of
from .units import Unit

IMPORT_ONLY = re.compile(r"^\s*@\S+\s*$")

MIN_DUP_LEN = 20  # norm shorter than this is too generic to call a duplicate
EDIT_SIMILARITY = 0.6  # token Jaccard at or above this = same rule, edited


@dataclass
class Finding:
    level: str  # ERR | WARN
    kind: str
    unit: Unit
    detail: str = ""
    fix: tuple | None = None  # ("delete",) | ("rewrite", [(old, new), ...])

    @property
    def file(self):
        return self.unit.file

    @property
    def line(self):
        return self.unit.start


@dataclass
class Removed:
    shown: list[Finding]
    silent: list[tuple[Unit, str]]  # (unit, reason)


def check_units(units: list[Unit], loaded: set[str]) -> list[Finding]:
    out: list[Finding] = []
    seen: dict[tuple[str, str], Unit] = {}
    for u in units:
        out += _ref_findings(u)
        if dup := _dup_finding(u, seen, loaded):
            out.append(dup)
    return out


def check_removed(base: list[Unit], head: list[Unit], base_loaded: set[str], head_loaded: set[str]) -> Removed:
    """Units gone from what the agent loads. Silent when moved, edited, or pointing only at dead refs.

    A whole file dropping out of the loaded set (an @import removed) is one finding, not one per unit."""
    head_norms = {u.norm for u in head if u.file in head_loaded}
    shown, silent = [], []
    for f in sorted(base_loaded - head_loaded):
        units = [u for u in base if u.file == f]
        if units:
            shown.append(Finding("ERR", "unloaded file", units[0], f"{f}: {len(units)} units no longer loaded (@import removed?)"))
    for u in base:
        if u.file not in base_loaded or u.file not in head_loaded or u.norm in head_norms:
            continue
        if IMPORT_ONLY.match(u.text):  # the import line is reported via "unloaded file"
            continue
        if any(_similar(u.norm, h) for h in head_norms):
            silent.append((u, "edited"))
        elif _dead(u) and not _live(u):
            silent.append((u, "dead refs"))
        else:
            shown.append(Finding("WARN", "removed", u, ", ".join(_live(u))))
    return Removed(shown, silent)


def _ref_findings(u: Unit) -> list[Finding]:
    out = []
    if moved := [(ref, r.target) for ref, r in u.refs.items() if r.status == "moved"]:
        detail = "; ".join(f"{old} → {new}" for old, new in moved)
        out.append(Finding("WARN", "moved ref", u, detail, ("rewrite", moved)))
    if amb := [(ref, r.target) for ref, r in u.refs.items() if r.status == "ambiguous"]:
        detail = "; ".join(f"{ref}: {hits}" for ref, hits in amb)
        out.append(Finding("WARN", "ambiguous ref", u, detail))
    if dead := _dead(u):
        deletable = not _live(u)
        note = "" if deletable else "  (kept: other live refs)"
        out.append(Finding("ERR", "dead ref", u, ", ".join(dead) + note, ("delete",) if deletable else None))
    return out


def _dup_finding(u: Unit, seen: dict, loaded: set[str]) -> Finding | None:
    if len(u.norm) <= MIN_DUP_LEN:
        return None
    key = (group_of(u.file, loaded), u.norm)
    if (first := seen.get(key)) is None:
        seen[key] = u
        return None
    assert group_of(first.file, loaded) == group_of(u.file, loaded), "dup across consumer groups"
    return Finding("ERR", "dup", u, f"of {first.file}:L{first.start}", ("delete",))


def _live(u: Unit) -> list[str]:
    return [r for r, s in u.refs.items() if s.live]


def _dead(u: Unit) -> list[str]:
    return [r for r, s in u.refs.items() if s.status == "dead"]


def _similar(a: str, b: str) -> bool:
    ta, tb = set(a.split()), set(b.split())
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= EDIT_SIMILARITY
