"""Core data models (OZ-001)."""
from __future__ import annotations

import bisect
import enum
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


class Severity(str, enum.Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"

    @classmethod
    def parse(cls, value: Any) -> "Severity":
        if isinstance(value, Severity):
            return value
        text = str(value).strip().lower()
        if text == "warn":
            text = "warning"
        try:
            return cls(text)
        except ValueError:
            raise ValueError("invalid severity: %r" % (value,)) from None

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value


@dataclass
class TextEdit:
    """Replace ``text[start_offset:end_offset]`` of the ORIGINAL text with ``replacement`` (OZ-027)."""

    start_offset: int
    end_offset: int
    replacement: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"start_offset": self.start_offset, "end_offset": self.end_offset,
                "replacement": self.replacement}


@dataclass
class Fix:
    """An automatic fix: a list of edits applied together or not at all (OZ-027)."""

    edits: List[TextEdit] = field(default_factory=list)
    description: str = ""

    def __iter__(self):
        return iter(self.edits)

    def __len__(self) -> int:
        return len(self.edits)

    def to_dict(self) -> Dict[str, Any]:
        return {"description": self.description, "edits": [e.to_dict() for e in self.edits]}


@dataclass
class Diagnostic:
    """A single finding. Lines and columns are 1-based; end_column is exclusive."""

    rule_id: str
    message: str
    severity: Severity
    line: int
    column: int
    end_line: int
    end_column: int
    fix_hint: Optional[str] = None
    fix: Optional[Fix] = None

    def to_dict(self) -> Dict[str, Any]:
        data = {
            "rule_id": self.rule_id,
            "message": self.message,
            "severity": self.severity.value,
            "line": self.line,
            "column": self.column,
            "end_line": self.end_line,
            "end_column": self.end_column,
            "fix_hint": self.fix_hint,
        }
        if self.fix is not None:
            data["fix"] = self.fix.to_dict()
        return data


@dataclass
class Prompt:
    path: str
    text: str
    lines: List[str] = field(default_factory=list)
    _starts: List[int] = field(default_factory=list, repr=False, compare=False)

    def __post_init__(self) -> None:
        raw = self.text.split("\n")
        if not self.lines:
            self.lines = [ln[:-1] if ln.endswith("\r") else ln for ln in raw]
        starts = [0]
        for ln in raw[:-1]:
            starts.append(starts[-1] + len(ln) + 1)
        self._starts = starts

    @classmethod
    def from_text(cls, text: str, path: str = "<stdin>") -> "Prompt":
        return cls(path=path, text=text)

    def position(self, offset: int) -> Tuple[int, int]:
        """Return the 1-based (line, column) for a character offset."""
        offset = max(0, min(offset, len(self.text)))
        idx = bisect.bisect_right(self._starts, offset) - 1
        return idx + 1, offset - self._starts[idx] + 1


@dataclass
class FileResult:
    path: str
    diagnostics: List[Diagnostic]
    tokens: int = 0
