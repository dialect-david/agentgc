import argparse
import re
import sys
from pathlib import Path

from .run import BadRef, Report, run

ICON = {"ERR": "❌", "WARN": "⚠ ", "INFO": "✓ "}


def main(argv=None) -> int:
    a = _args(argv)
    if a.llm and not a.base:
        print("--llm needs --base")
        return 2
    try:
        report = run(Path(a.path).resolve(), base=a.base, do_fix=a.fix, force=a.force, use_llm=a.llm)
    except BadRef as e:
        print(e)
        return 2
    if not report.files:
        print("no AGENTS.md / CLAUDE.md found")
        return 0
    (_print_md if a.format == "md" else _print)(report, a)
    return 1 if report.errors else 0


def _args(argv):
    ap = argparse.ArgumentParser(prog="agentgc", description="Find dead weight in AGENTS.md / CLAUDE.md.")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--base", help="git ref; also list units removed since this ref")
    ap.add_argument("--fix", action="store_true", help="apply mechanical fixes (moved ref, dead ref, dup)")
    ap.add_argument("--force", action="store_true", help="allow --fix to delete >25%% of a file")
    ap.add_argument("--verbose", action="store_true", help="also list silent removed units and llm 'covered' rows")
    ap.add_argument("--format", choices=["text", "md"], default="text", help="md = paste into a PR comment")
    ap.add_argument("--llm", action="store_true", help="with --base: ask `claude -p` whether each removed unit survives in the new file")
    return ap.parse_args(argv)


def _shown(r: Report, a):
    removed = r.removed.shown if r.removed else []
    if r.audit:
        removed = [f for f in r.audit if f.level != "INFO" or a.verbose]
    return removed, r.findings


def _summary(r: Report, a) -> list[str]:
    """One line per thing the reader must do. Empty list = nothing to do."""
    out = []
    removed, findings = _shown(r, a)
    if r.removed is not None:
        n = len(removed)
        kind = "verdicts to read" if r.audit else "removed rules to read"
        out.append(f"{n} {kind} (vs {a.base})" if n else f"nothing removed from what Claude Code loads (vs {a.base})")
    if r.unloaded:
        out.append(f"{', '.join(r.unloaded)}: not loaded by Claude Code (no @import)")
    fixable = len(r.fixable)
    manual = [f for f in findings if f.level == "ERR" and not f.fix]
    if fixable:
        out.append(f"{fixable} unit{'s' if fixable > 1 else ''} with stale refs" + (" fixed" if a.fix else " — run with --fix"))
    if manual:
        n = len(manual)
        out.append(f"{n} dead ref{'s' if n > 1 else ''} need{'' if n > 1 else 's'} a hand (unit also has live refs)")
    for ref in r.refused:
        out.append(f"refused: {ref}; rerun with --force if intended")
    return out


def _print(r: Report, a):
    removed, findings = _shown(r, a)
    for line in _summary(r, a) or ["clean"]:
        print(line)
    if a.verbose and r.removed and r.removed.silent:
        print()
        for u, why in r.removed.silent:
            print(f"   {u.file}:L{u.start:<5} {why:<12} \"{u.short()}\"")
    if rows := [_row(f) for f in removed + findings]:
        print()
        _table(["", "Where", "Check", "Detail", "Rule"], rows)


def _row(f) -> list[str]:
    return [ICON[f.level].strip(), f"{f.file}:L{f.line}", f.kind, f.detail, _cell(f.unit.short(60))]


def _table(header: list[str], rows: list[list[str]]):
    widths = [max(len(c) for c in col) for col in zip(header, *rows)]
    for cells in [header, *rows]:
        print("  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip())


def _print_md(r: Report, a):
    removed, findings = _shown(r, a)
    print("**agentgc**")
    for line in _summary(r, a) or ["clean"]:
        print(f"- {line}")
    if not (removed or findings):
        return
    print("\n| | Where | Check | Detail | Rule |\n|---|---|---|---|---|")
    for f in removed + findings:
        print(f"| {ICON[f.level].strip()} | `{f.file}:L{f.line}` | {f.kind} | {_cell(f.detail)} | {_cell(f.unit.short(70))} |")


def _cell(s: str) -> str:
    s = re.sub(r"^\s*(?:[-*+>]|\d+\.)\s+", "", s)
    return s.replace("|", "\\|").replace("\n", " ")


if __name__ == "__main__":
    sys.exit(main())
