"""Orchestration: load repo, parse, check, optionally fix. No printing."""
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import checks, fix, groups, llm, symbols
from .refs import Repo, extract
from .units import Unit, parse


@dataclass
class Report:
    files: list[str]
    unloaded: list[str]
    units: list[Unit]
    findings: list[checks.Finding]
    removed: checks.Removed | None = None
    applied: int = 0
    refused: list[fix.Refused] = field(default_factory=list)
    audit: list[checks.Finding] = field(default_factory=list)

    @property
    def errors(self):
        shown = self.removed.shown if self.removed else []
        return [f for f in shown + self.findings + self.audit if f.level == "ERR"]

    @property
    def fixable(self):
        return [f for f in self.findings if f.fix]


def run(root: Path, base: str | None = None, do_fix: bool = False, delete: bool = False, force: bool = False,
        use_llm: bool = False, llm_runner=None) -> Report:
    repo = Repo(root)
    files = groups.rule_files(repo.files)
    loaded = groups.loaded_files(files, repo.read)
    units = _units(sorted(set(files) | loaded), repo.read, repo)
    report = Report(files, [f for f in files if f not in loaded], units, checks.check_units(units, loaded))
    if base:
        report.removed = _removed(root, repo, base, units, loaded)
        report.findings += symbols.check_symbols(root, base, units, set(files) | loaded)
        if use_llm:
            head_files = {f: repo.read(f) or "" for f in sorted(loaded)}
            report.audit = llm.audit([f.unit for f in report.removed.shown], head_files, llm_runner)
    if do_fix and report.fixable:
        report.applied, report.refused = fix.apply(root, report.findings, delete, force)
    return report


def _units(files, read, repo) -> list[Unit]:
    out = []
    for f in files:
        if (text := read(f)) is not None:
            out += [extract(u, repo) for u in parse(text, f)]
    return out


class BadRef(Exception):
    pass


def _removed(root, repo, base, head_units, head_loaded) -> checks.Removed:
    if subprocess.run(["git", "rev-parse", "--verify", "-q", base], cwd=root, capture_output=True).returncode:
        raise BadRef(f"unknown git ref: {base}")
    base_files = groups.rule_files(_git_ls(root, base))
    read = lambda f: _git_show(root, base, f)
    base_loaded = groups.loaded_files(base_files, read)
    base_units = _units(sorted(set(base_files) | base_loaded), read, repo)
    return checks.check_removed(base_units, head_units, base_loaded, head_loaded)


def _git_ls(root, ref) -> list[str]:
    r = subprocess.run(["git", "ls-tree", "-r", "--name-only", ref], cwd=root, capture_output=True, text=True)
    return r.stdout.split()


def _git_show(root, ref, file) -> str | None:
    r = subprocess.run(["git", "show", f"{ref}:{file}"], cwd=root, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None
