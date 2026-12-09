import subprocess
from pathlib import Path

import pytest

from agentgc import run


def _git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    """Build a git repo from {path: content}. Returns a handle with .write/.commit/.run."""

    class Handle:
        root = tmp_path

        def write(self, files: dict):
            for p, content in files.items():
                f = tmp_path / p
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(content)
            return self

        def commit(self, msg="c"):
            _git(tmp_path, "add", "-A")
            _git(tmp_path, "commit", "-qm", msg)
            return self

        def run(self, **kw):
            return run(tmp_path, **kw)

        def read(self, p):
            return (tmp_path / p).read_text()

    _git(tmp_path, "init", "-q", "-b", "main")
    return Handle()


def kinds(report):
    return sorted(f.kind for f in report.findings)


def removed_kinds(report):
    return sorted(f.kind for f in report.removed.shown), sorted(why for _, why in report.removed.silent)
