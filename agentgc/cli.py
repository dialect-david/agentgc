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
        report = run(Path(a.path).resolve(), base=a.base, do_fix=a.fix, delete=a.delete, force=a.force, use_llm=a.llm)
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
    ap.add_argument("--fix", action="store_true", help="rewrite moved paths in place")
    ap.add_argument("--delete", action="store_true", help="with --fix: also delete units whose refs are all dead, and duplicates")
    ap.add_argument("--force", action="store_true", help="allow --delete to remove >25%% of a file")
    ap.add_argument("--verbose", action="store_true", help="also list ambiguous refs, silent removed units, and llm 'covered' rows")
    ap.add_argument("--format", choices=["text", "md"], default="text", help="md = paste into a PR comment")
    ap.add_argument("--annotate", action="store_true",
                    help="with --base: write a copy of the old file with each verdict as a comment under its rule")
    ap.add_argument("--llm", action="store_true", help="with --base: ask `claude -p` whether each removed unit survives in the new file")
    return ap.parse_args(argv)


# ---------- rendering: grouped by what the reader does ----------

def _sections(r: Report, a) -> list[tuple[str, list[tuple[str, str, str]]]]:
    """[(heading, [(where, what, rule)])]. Empty list = clean."""
    out = []
    removed = r.removed.shown if r.removed else []
    if r.audit:
        absent = [f for f in r.audit if f.kind == "llm: absent"]
        weak = [f for f in r.audit if f.kind == "llm: weakened"]
        none = [f for f in r.audit if f.kind == "llm: no verdict"]
        covered = [f for f in r.audit if f.kind == "llm: covered"]
        out.append((f"Claude says these rules are gone ({len(absent)})", [_item(f, f.detail) for f in absent]))
        out.append((f"Claude says these rules were weakened ({len(weak)})", [_item(f, f.detail.replace("L", "now at line ", 1).replace(" — ", ": ", 1)) for f in weak]))
        if none:
            out.append((f"Claude gave no verdict ({len(none)})", [_item(f, "") for f in none]))
        if a.verbose:
            out.append((f"Claude says these are still covered ({len(covered)})", [_item(f, f"now at {f.detail}") for f in covered]))
    elif r.removed is not None:
        out.append((f"Removed rules to read ({len(removed)})",
                    [_item(f, f"mentions {f.detail}" if f.detail else "") for f in removed]))
    if a.verbose and r.removed and r.removed.silent:
        out.append((f"Removed but accounted for ({len(r.removed.silent)})",
                    [(f"{u.file} line {u.start}", why, u.short(70)) for u, why in r.removed.silent]))
    auto = [f for f in r.findings if f.fix and f.fix[0] == "rewrite"]
    dele = [f for f in r.findings if f.fix and f.fix[0] == "delete"]
    hand = [f for f in r.findings if not f.fix and f.level != "INFO"]
    info = [f for f in r.findings if f.level == "INFO"]
    out.append((("Fixed automatically" if a.fix else "Fix automatically with --fix") + f" ({len(auto)})",
                [_item(f, _plain(f)) for f in auto]))
    out.append((("Deleted" if a.fix and a.delete else "Delete with --fix --delete") + f" ({len(dele)})",
                [_item(f, _plain(f)) for f in dele]))
    if a.verbose:
        out.append((f"Fine, but could be more specific ({len(info)})", [_item(f, _plain(f)) for f in info]))
    out.append((f"Needs a human ({len(hand)})", [_item(f, _plain(f)) for f in hand]))
    return [(h, items) for h, items in out if items]


def _item(f, what: str):
    return (f"{f.file} line {f.line}", what, f.unit.short(70))


def _plain(f) -> str:
    if f.kind == "moved ref":
        return "; ".join(f"{o} isn't there; the only {Path(o).name} is {n}" for o, n in f.fix[1])
    if f.kind == "dead ref":
        refs = f.detail.split("  (")[0]
        return f"{refs} doesn't exist" + ("" if f.fix else "; left in place because the line also points at things that exist")
    if f.kind == "ambiguous ref":
        return "; ".join(f"{ref} could be any of {hits}" for ref, hits in (d.split(": ", 1) for d in f.detail.split("; ")))
    if f.kind == "dead symbol":
        return f"{f.detail} no longer appears anywhere in the code (it did at the base ref)"
    if f.kind == "dup":
        return f"duplicate {f.detail}"
    return f.detail


def _headline(r: Report, a) -> list[str]:
    out = []
    if r.removed is not None:
        n = len(r.removed.shown)
        out.append("Nothing was removed from the rules Claude Code reads." if n == 0
                   else f"{n} rule{'s' if n > 1 else ''} removed from what Claude Code reads (vs {a.base}).")
    for f in r.unloaded:
        out.append(f"{f} is not read by Claude Code: CLAUDE.md doesn't import it.")
    for ref in r.refused:
        out.append(f"Refused to delete {ref.planned} of {ref.total} lines in {ref.file}; rerun with --force if intended.")
    return out


def _print(r: Report, a):
    """Compiler-style: one `path:line: message` per finding, clickable in IDE terminals."""
    for line in _headline(r, a):
        print(line)
    sections = _sections(r, a)
    if not sections and not _headline(r, a):
        print("Clean.")
    for heading, items in sections:
        print(f"\n{heading}")
        for where, what, rule in items:
            path, _, line = where.partition(" line ")
            print(f"{path}:{line}: {what or heading.rstrip('0123456789 ()').lower()}")
    if a.annotate and r.removed is not None:
        for path in _write_annotated(r, a):
            print(f"\nannotated {a.base} copy: {path}")


def _write_annotated(r: Report, a) -> list[str]:
    """Base-side files with each removed rule's verdict inserted as a comment beneath it."""
    import tempfile
    from .run import _git_show
    notes: dict[tuple[str, int], str] = {}
    for f in (r.audit or (r.removed.shown if r.removed else [])):
        if f.level == "INFO" and not a.verbose:
            continue
        label = {"llm: absent": "GONE", "llm: weakened": "WEAKENED", "llm: covered": "covered",
                 "llm: no verdict": "NO VERDICT", "removed": "REMOVED"}.get(f.kind, f.kind)
        notes[(f.file, f.unit.end)] = f"<!-- agentgc: {label}" + (f" — {f.detail}" if f.detail else "") + " -->"
    out = []
    root = Path(a.path).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="agentgc-"))
    for file in sorted({f for f, _ in notes}):
        text = _git_show(root, a.base, file)
        if text is None:
            continue
        lines = text.splitlines()
        for n in sorted((n for f, n in notes if f == file), reverse=True):
            lines.insert(n, notes[(file, n)])
        dest = tmp / file.replace("/", "__")
        dest.write_text("\n".join(lines) + "\n")
        out.append(str(dest))
    return out


def _print_md(r: Report, a):
    print("**agentgc**")
    for line in _headline(r, a):
        print(f"- {line}")
    sections = _sections(r, a)
    if not sections and not _headline(r, a):
        print("- Clean.")
    for heading, items in sections:
        print(f"\n**{heading}**")
        for where, what, rule in items:
            print(f"- `{where}` — {what}" if what else f"- `{where}`")
            print(f"  > {_cell(rule)}")


def _cell(s: str) -> str:
    s = re.sub(r"^\s*(?:[-*+>]|\d+\.)\s+", "", s)
    return s.replace("|", "\\|").replace("\n", " ")


if __name__ == "__main__":
    sys.exit(main())
