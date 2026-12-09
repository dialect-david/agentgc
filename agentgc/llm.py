"""Optional coverage audit of removed units, via `claude -p`. Deterministic input, fixed output schema.

Not part of the core: only runs with --llm, only on the units the core already classed as removed.
"""
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from .checks import Finding
from .units import Unit

MODEL = "opus"
VERDICTS = ("covered", "weakened", "absent")

PROMPT = """You are auditing an edit to an AI agent's rules file.

OLD RULES below were removed in the edit. NEW FILE below is the current file, line-numbered.
For each OLD rule decide whether the NEW FILE still carries it.

Output exactly one JSON object per OLD rule, one per line, nothing else:
{{"id": <id>, "verdict": "covered" | "weakened" | "absent", "line": <NEW line number or null>, "note": "<= 15 words>"}}

- covered: same obligation, same strength, at the cited line.
- weakened: present but softer, narrower, or missing a reason/exception the old rule had. Cite line, note what was lost.
- absent: no equivalent. line null, note what was lost.
- Do not assess quality. Do not suggest edits. Do not output anything but the JSON lines.

OLD RULES
{old}

NEW FILE
{new}
"""


@dataclass
class Row:
    id: int
    verdict: str
    line: int | None
    note: str


def audit(removed: list[Unit], head_files: dict[str, str], run: Callable[[str], str] | None = None) -> list[Finding]:
    if not removed:
        return []
    prompt = build_prompt(removed, head_files)
    rows = parse_rows((run or run_claude)(prompt))
    return _findings(removed, rows)


def build_prompt(removed: list[Unit], head_files: dict[str, str]) -> str:
    old = "\n".join(f"[{i}] {u.file}:L{u.start}\n{u.text}" for i, u in enumerate(removed))
    new = "\n\n".join(f"== {f} ==\n" + _numbered(text) for f, text in head_files.items())
    return PROMPT.format(old=old, new=new)


def parse_rows(output: str) -> dict[int, Row]:
    rows = {}
    for line in output.splitlines():
        line = line.strip().strip("`")
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
            v = str(d.get("verdict", "")).lower()
            if v in VERDICTS:
                rows[int(d["id"])] = Row(int(d["id"]), v, _int_or_none(d.get("line")), str(d.get("note", ""))[:120])
        except (ValueError, KeyError, TypeError):
            continue
    return rows


def run_claude(prompt: str) -> str:
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("`claude` CLI not found; --llm needs Claude Code installed")
    r = subprocess.run([exe, "-p", "--model", MODEL, "--output-format", "text"],
                       input=prompt, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"claude -p failed: {r.stderr.strip()[:300]}")
    return r.stdout


def _findings(removed: list[Unit], rows: dict[int, Row]) -> list[Finding]:
    out = []
    for i, u in enumerate(removed):
        row = rows.get(i)
        if row is None:
            out.append(Finding("WARN", "llm: no verdict", u))
        elif row.verdict == "absent":
            out.append(Finding("ERR", "llm: absent", u, row.note))
        elif row.verdict == "weakened":
            out.append(Finding("WARN", "llm: weakened", u, f"L{row.line} — {row.note}"))
        else:
            out.append(Finding("INFO", "llm: covered", u, f"L{row.line}"))
    return out


def _numbered(text: str) -> str:
    return "\n".join(f"{n:>4} {line}" for n, line in enumerate(text.splitlines(), 1))


def _int_or_none(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None
