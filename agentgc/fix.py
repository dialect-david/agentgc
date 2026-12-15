"""The only module that writes. Rewrites by default; deletes only when asked; refuses mass deletion without force."""
import re
from pathlib import Path

from .checks import Finding

MAX_DELETE_FRACTION = 0.25
MIN_DELETE_LINES = 8  # breaker only matters on real files, not 10-line fixtures


class Refused(Exception):
    def __init__(self, file: str, planned: int, total: int):
        self.file, self.planned, self.total = file, planned, total
        super().__init__(f"would delete {planned}/{total} lines of {file} (>{int(MAX_DELETE_FRACTION * 100)}%)")


def apply(root: Path, findings: list[Finding], delete: bool = False, force: bool = False) -> tuple[int, list[Refused]]:
    """Returns (fixes applied, files refused)."""
    applied, refused = 0, []
    for file, fs in _by_file(findings, delete).items():
        try:
            applied += _fix_file(root / file, fs, force)
        except Refused as r:
            refused.append(r)
    return applied, refused


def _by_file(findings, delete: bool) -> dict[str, list[Finding]]:
    out: dict[str, list[Finding]] = {}
    for f in findings:
        if f.fix and (delete or f.fix[0] == "rewrite"):
            out.setdefault(f.file, []).append(f)
    return out


def _fix_file(path: Path, fs: list[Finding], force: bool) -> int:
    lines = path.read_text().splitlines(keepends=True)
    deletes = _planned_deletes(fs)
    if _too_many(deletes, lines) and not force:
        raise Refused(str(path.name), len(deletes), len(lines))
    for f in fs:
        if f.fix[0] == "rewrite":
            _rewrite(lines, f)
    kept = [l for i, l in enumerate(lines) if i not in deletes]
    text = re.sub(r"\n{3,}", "\n\n", "".join(kept)) if deletes else "".join(kept)
    path.write_text(text)
    return len(fs)


def _planned_deletes(fs) -> set[int]:
    out: set[int] = set()
    for f in fs:
        if f.fix[0] == "delete":
            out.update(range(f.unit.start - 1, f.unit.end))
    return out


def _too_many(deletes: set[int], lines: list[str]) -> bool:
    return len(deletes) >= MIN_DELETE_LINES and len(deletes) / max(len(lines), 1) > MAX_DELETE_FRACTION


def _rewrite(lines: list[str], f: Finding):
    for old, new in f.fix[1]:
        pat = re.compile(rf"(?<![\w/.-]){re.escape(old)}(?![\w/.-])")
        for i in range(f.unit.start - 1, f.unit.end):
            lines[i] = pat.sub(new, lines[i])
