import argparse
import sys
from pathlib import Path

from .run import Report, run

ICON = {"ERR": "❌", "WARN": "⚠ ", "INFO": "✓ "}


def main(argv=None) -> int:
    a = _args(argv)
    if a.llm and not a.base:
        print("--llm needs --base")
        return 2
    report = run(Path(a.path).resolve(), base=a.base, do_fix=a.fix, force=a.force, use_llm=a.llm)
    if not report.files:
        print("no AGENTS.md / CLAUDE.md found")
        return 0
    _print(report, a)
    return 1 if report.errors else 0


def _args(argv):
    ap = argparse.ArgumentParser(prog="agentgc", description="Find dead weight in AGENTS.md / CLAUDE.md.")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--base", help="git ref; also list units removed since this ref")
    ap.add_argument("--fix", action="store_true", help="apply mechanical fixes (moved ref, dead ref, dup)")
    ap.add_argument("--force", action="store_true", help="allow --fix to delete >25%% of a file")
    ap.add_argument("--verbose", action="store_true", help="also list silent removed units and llm 'covered' rows")
    ap.add_argument("--llm", action="store_true", help="with --base: ask `claude -p` whether each removed unit survives in the new file")
    return ap.parse_args(argv)


def _print(r: Report, a):
    multi = len(r.files) > 1
    if r.unloaded:
        print(f"not loaded by Claude Code (no CLAUDE.md @import): {', '.join(r.unloaded)}\n")
    if r.removed:
        print(f"removed {len(r.removed.shown) + len(r.removed.silent)} units vs {a.base}, {len(r.removed.silent)} silent\n")
        if a.verbose:
            for u, why in r.removed.silent:
                print(f"   {u.file}:L{u.start:<5} {why:<12} \"{u.short()}\"")
            print()
    shown = (r.removed.shown if r.removed else []) + r.findings
    if r.audit:  # llm verdicts replace the raw removed list
        shown = [f for f in r.audit if f.level != "INFO" or a.verbose] + r.findings
    for f in shown:
        loc = f"{f.file}:L{f.line}" if multi else f"L{f.line}"
        print(f"{ICON[f.level]} {loc:<22} {f.kind:<16} {f.detail}")
        print(f"   \"{f.unit.short()}\"")
    errs = sum(1 for f in shown if f.level == "ERR")
    warns = sum(1 for f in shown if f.level == "WARN")
    print(f"\n{len(r.units)} units, {errs} errors, {warns} warnings, {len(r.fixable)} fixable")
    for ref in r.refused:
        print(f"refusing: {ref}; rerun with --force if intended")
    if a.fix and r.fixable:
        print(f"applied {r.applied} fixes — review with git diff")


if __name__ == "__main__":
    sys.exit(main())
