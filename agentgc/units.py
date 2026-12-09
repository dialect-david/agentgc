"""Split a rule file into units: one bullet or one blank-line-delimited paragraph."""
import re
from dataclasses import dataclass, field

BULLET = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
_BULLET_MARK = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+", re.M)
_NON_WORD = re.compile(r"[\W_]+")


@dataclass
class Unit:
    file: str
    start: int  # 1-based, inclusive
    end: int
    text: str
    refs: dict = field(default_factory=dict)  # ref text -> Resolution

    @property
    def norm(self) -> str:
        """Identity for dup / moved comparison: bullet markers, punctuation and case removed."""
        return _NON_WORD.sub(" ", _BULLET_MARK.sub("", self.text)).strip().lower()

    def short(self, n: int = 90) -> str:
        s = " ".join(self.text.split())
        return s if len(s) <= n else s[: n - 1] + "…"


def parse(text: str, file: str) -> list[Unit]:
    return _Parser(file).feed(text.splitlines())


class _Parser:
    def __init__(self, file: str):
        self.file = file
        self.units: list[Unit] = []
        self.buf: list[str] = []
        self.start: int | None = None
        self.in_fence = False

    def feed(self, lines: list[str]) -> list[Unit]:
        for n, line in enumerate(lines, 1):
            self._line(n, line)
        self._flush(len(lines))
        return self.units

    def _line(self, n: int, line: str):
        if line.lstrip().startswith("```"):
            self.in_fence = not self.in_fence
            self._append(n, line)
            return
        if self.in_fence:
            self._append(n, line)
            return
        if not line.strip():
            self._flush(n - 1)
            return
        if line.startswith("#"):
            self._flush(n - 1)
            return
        if BULLET.match(line) and self.buf and not line[0].isspace():
            self._flush(n - 1)
        self._append(n, line)

    def _append(self, n: int, line: str):
        if self.start is None:
            self.start = n
        self.buf.append(line)

    def _flush(self, end: int):
        if self.buf and "".join(self.buf).strip():
            self.units.append(Unit(self.file, self.start, end, "\n".join(self.buf)))
        self.buf, self.start = [], None
