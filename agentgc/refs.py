"""Find references in a unit (paths, npm scripts, make targets) and resolve them against the repo."""
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .units import Unit

EXT = r"(?:py|ts|tsx|js|jsx|mjs|cjs|md|json|ya?ml|toml|sh|sql|go|rs|java|kt|rb|css|scss|html|env|txt|cfg|ini|lock)"
HAS_EXT = re.compile(rf"\.{EXT}$")
BARE_EXT = re.compile(rf"^\.{EXT}$")
PATH = re.compile(rf"(?<![\w@:/.-])((?:\.{{0,2}}/)?(?:[\w.-]+/)+[\w.*-]*|[\w-]+\.{EXT})(?![\w/.-])")
TICK = re.compile(r"`([^`\n]+)`")
IMPORT = re.compile(r"(?<!\w)@((?:~/|\.{0,2}/)?[\w./-]+)")
SCRIPT = re.compile(r"\b(?:npm run|pnpm(?: run)?|yarn(?: run)?)\s+([\w:.-]+)")
MAKE = re.compile(r"\bmake\s+([\w.-]+)")
URL = re.compile(r"https?://\S+")
FENCE = re.compile(r"```.*?```", re.S)
DOMAIN = re.compile(r"^[\w-]+\.(com|org|io|net|dev|ai|co|uk|au)(/|$)")
SCOPED_PKG = re.compile(r"^@[\w-]+(/[\w.*-]+)+$")  # @scope/pkg, @cf/provider/model
NUMBER = re.compile(r"^\d[\d./-]*$")
TEMPLATE_CHARS = set("<>{}$")
SKIP_PREFIX = ("http", "localhost", "~", "/dev/", "/tmp", "/usr", "/etc", "/var", "/bin", "refs/")


@dataclass(frozen=True)
class Resolution:
    status: str  # ok | dead | moved
    target: str = ""  # new path when moved

    @property
    def live(self):
        return self.status in ("ok", "moved", "ambiguous")


OK = Resolution("ok")
DEAD = Resolution("dead")


class Repo:
    """Read-only view of what exists: files, dirs, package scripts, make targets."""

    def __init__(self, root: Path):
        self.root = root
        self.files = _list_files(root)
        self.dirs = {str(Path(f).parent) for f in self.files} | {"."}
        self.top_dirs = {d.split("/")[0] for d in self.dirs if d != "."}
        self.by_base: dict[str, list[str]] = {}
        for f in self.files:
            self.by_base.setdefault(Path(f).name, []).append(f)
        self.scripts = _package_scripts(root, self.files)
        self.make_targets = _make_targets(root, self.files)

    def read(self, f: str) -> str | None:
        p = self.root / f
        return p.read_text(errors="ignore") if p.exists() else None

    def resolve_path(self, ref: str, from_file: str) -> Resolution:
        ref = ref.rstrip("/.,;:")
        if ref.startswith(SKIP_PREFIX):
            return OK
        for c in _candidates(ref, from_file):
            if "*" in c:
                if self._glob_prefix_exists(c):
                    return OK
                continue
            if c in self.files or c in self.dirs or c == ".":
                return OK
        base = Path(ref).name
        hits = self.by_base.get(base, [])
        if "*" not in base and len(hits) == 1:
            return Resolution("moved", hits[0])
        if "*" not in base and len(hits) > 1:
            return Resolution("ambiguous", ", ".join(sorted(hits)))
        return DEAD

    def resolve_script(self, name: str) -> Resolution:
        return OK if not self.scripts or name in self.scripts else DEAD

    def resolve_make(self, name: str) -> Resolution:
        return OK if not self.make_targets or name in self.make_targets else DEAD

    def _glob_prefix_exists(self, pattern: str) -> bool:
        prefix = pattern.split("*")[0].rstrip("/")
        return not prefix or prefix in self.dirs or any(f.startswith(prefix) for f in self.files)


def extract(unit: Unit, repo: Repo) -> Unit:
    """Populate unit.refs. Backticked tokens are trusted; bare prose needs slash + extension."""
    text = FENCE.sub("", URL.sub("", unit.text))
    for tok in TICK.findall(text):
        tok = tok.strip()
        if " " not in tok and (p := _as_path(tok, ticked=True)) and _plausible_dir(p, repo):
            unit.refs[p] = repo.resolve_path(p, unit.file)
    bare = TICK.sub(" ", text)
    for tok in PATH.findall(bare):
        if p := _as_path(tok, ticked=False):
            unit.refs[p] = repo.resolve_path(p, unit.file)
    for tok in IMPORT.findall(bare):  # Claude Code does not evaluate imports inside code spans
        if not (SCOPED_PKG.match("@" + tok) and not HAS_EXT.search(tok)):
            unit.refs[tok] = repo.resolve_path(tok, unit.file)
    for name in SCRIPT.findall(text):
        unit.refs[f"npm run {name}"] = repo.resolve_script(name)
    for name in MAKE.findall(text):
        unit.refs[f"make {name}"] = repo.resolve_make(name)
    return unit


def _as_path(tok: str, ticked: bool) -> str | None:
    """Return tok if it plausibly names a repo file; None for prose, domains, packages, commands."""
    p = tok.rstrip("/.,;:")
    if not p or p.startswith(SKIP_PREFIX) or DOMAIN.match(p) or NUMBER.match(p):
        return None
    if TEMPLATE_CHARS & set(p) or "..." in p or BARE_EXT.match(p):
        return None
    if SCOPED_PKG.match(p) and not HAS_EXT.search(p):
        return None
    if p.startswith("/") and not os.path.exists(p):  # slash command or system path
        return None
    has_ext, has_slash = bool(HAS_EXT.search(p)), "/" in p
    if ticked:
        return p if (has_slash or has_ext) else None
    if (has_slash and has_ext) or p.startswith(("./", "../")):
        return p
    return None


def _plausible_dir(p: str, repo: Repo) -> bool:
    """A slash-only token (no extension) must start in a directory the repo has, else it is a method or route name."""
    if "/" not in p or HAS_EXT.search(p) or p.startswith(("./", "../", "/")):
        return True
    return p.split("/")[0] in repo.top_dirs


def _candidates(ref: str, from_file: str) -> list[str]:
    out = [ref.lstrip("./")]
    if not ref.startswith("/"):
        out.append(os.path.normpath(os.path.join(os.path.dirname(from_file), ref)))
    return out


def _list_files(root: Path) -> set[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout
        return set(out.split("\n")) - {""}
    except Exception:
        return _walk(root)


def _walk(root: Path) -> set[str]:
    skip = {".git", "node_modules", ".venv", "__pycache__"}
    out = set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in skip]
        out.update(os.path.relpath(os.path.join(d, f), root) for f in files)
    return out


def _package_scripts(root: Path, files: set[str]) -> set[str]:
    out = set()
    for f in files:
        if Path(f).name == "package.json":
            try:
                out |= set(json.loads((root / f).read_text()).get("scripts", {}))
            except Exception:
                pass
    return out


def _make_targets(root: Path, files: set[str]) -> set[str]:
    out = set()
    for f in files:
        if Path(f).name in {"Makefile", "makefile", "GNUmakefile"}:
            for line in (root / f).read_text(errors="ignore").splitlines():
                if m := re.match(r"^([\w.-]+)\s*:", line):
                    out.add(m.group(1))
    return out
