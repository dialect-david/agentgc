"""Code identifiers named in rule text. Only --base mode: a symbol is dead when git had it at base and
the working tree has it nowhere. Grep alone can't tell "deleted" from "never ours" (library annotations,
plugin tasks), so whole-file mode never runs this."""
import re
import subprocess
from pathlib import Path

from .checks import Finding
from .refs import FENCE, TICK, URL
from .units import Unit

SYMBOL = re.compile(r"^@?[A-Za-z_][A-Za-z0-9_]*$")
HUMP = re.compile(r"[a-z][A-Z]")


def is_symbol(tok: str) -> bool:
    """CamelCase with a hump, anything with an underscore, or @Annotation. Not plain words, not paths."""
    if not SYMBOL.match(tok) or len(tok.lstrip("@")) < 3:
        return False
    return tok.startswith("@") or "_" in tok or bool(HUMP.search(tok))


def symbols_in(unit: Unit) -> list[str]:
    text = FENCE.sub("", URL.sub("", unit.text))
    out = []
    for tok in TICK.findall(text):
        tok = tok.strip()
        if " " not in tok and is_symbol(tok) and tok not in out:
            out.append(tok)
    return out


def check_symbols(root: Path, base: str, units: list[Unit], rule_files: set[str]) -> list[Finding]:
    out = []
    excl = [f":(exclude){f}" for f in sorted(rule_files)]
    for u in units:
        dead = [s for s in symbols_in(u)
                if not _in_tree(root, s, None, excl) and _in_tree(root, s, base, excl)]
        if dead:
            out.append(Finding("ERR", "dead symbol", u, ", ".join(dead)))
    return out


def _in_tree(root: Path, sym: str, ref: str | None, excl: list[str]) -> bool:
    cmd = ["git", "grep", "-q", "-I", "-w", "-F", "-e", sym.lstrip("@")]
    cmd.append(ref) if ref else cmd.append("--untracked")
    cmd += ["--", ".", *excl]
    return subprocess.run(cmd, cwd=root, capture_output=True).returncode == 0
