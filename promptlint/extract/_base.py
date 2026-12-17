"""Shared building blocks for the extractors (OZ-028).

A :class:`Segment` is a piece of prompt text cut out of a source file together with a
per-character source map, so that a diagnostic raised on the segment can be reported at
the exact line/column of the original file.
"""
from __future__ import annotations

import bisect
import re
from typing import Callable, List, Optional, Tuple

Pos = Tuple[int, int]  # 1-based (line, column)


class ExtractError(Exception):
    """The file could not be parsed by its extractor (callers fall back to plain text)."""


class Source:
    """Original file text plus an offset -> (line, column) lookup."""

    def __init__(self, text: str) -> None:
        self.text = text
        starts = [0]
        idx = text.find("\n")
        while idx != -1:
            starts.append(idx + 1)
            idx = text.find("\n", idx + 1)
        self.starts = starts

    def pos(self, off: int) -> Pos:
        idx = bisect.bisect_right(self.starts, off) - 1
        return idx + 1, off - self.starts[idx] + 1

    def offset(self, line: int, col: int) -> int:
        line = max(1, min(line, len(self.starts)))
        return self.starts[line - 1] + max(col, 1) - 1


class Segment:
    """Prompt text with a source map: ``pos_map[i]`` is the original position of ``text[i]``
    (one extra trailing entry marks the end)."""

    def __init__(self, text: str, pos_map: List[Pos], kind: str = "") -> None:
        self.text = text
        self.pos_map = pos_map
        self.kind = kind
        self._src: Optional[Source] = None

    def _source(self) -> Source:
        if self._src is None:
            self._src = Source(self.text)
        return self._src

    def locate(self, line: int, col: int) -> Pos:
        """Map a 1-based position inside the segment text to the original file."""
        off = min(self._source().offset(line, col), len(self.text))
        return self.pos_map[off]

    def remap(self, diag) -> None:
        """Rewrite a Diagnostic (in place) from segment to original coordinates."""
        src = self._source()
        s = min(src.offset(diag.line, diag.column), len(self.text))
        e = min(src.offset(diag.end_line, diag.end_column), len(self.text))
        line, col = self.pos_map[s]
        if e > s:
            el, ec = self.pos_map[e - 1]
            if self.text[e - 1] == "\n":
                el, ec = el + 1, 1
            else:
                ec += 1
        else:
            el, ec = self.pos_map[e]
        if (el, ec) < (line, col):
            el, ec = line, col
        diag.line, diag.column, diag.end_line, diag.end_column = line, col, el, ec

    def words(self) -> int:
        return len([w for w in self.text.split() if any(c.isalpha() for c in w)])


class SegBuilder:
    def __init__(self, src: Source, kind: str = "") -> None:
        self.src = src
        self.kind = kind
        self.chars: List[str] = []
        self.pm: List[Pos] = []

    def add(self, s: str, off: int) -> None:
        """Characters copied 1:1 from ``src.text[off:off+len(s)]``."""
        for k, ch in enumerate(s):
            self.chars.append(ch)
            self.pm.append(self.src.pos(off + k))

    def add_at(self, s: str, off: int) -> None:
        """Characters (decoded escapes etc.) that all map to the position at ``off``."""
        p = self.src.pos(off)
        for ch in s:
            self.chars.append(ch)
            self.pm.append(p)

    def add_synth(self, s: str, off: int) -> None:
        """Synthesised text (placeholders): columns run on from ``off``."""
        line, col = self.src.pos(off)
        for k, ch in enumerate(s):
            self.chars.append(ch)
            self.pm.append((line, col + k))

    def add_segment(self, seg: Segment) -> None:
        self.chars.extend(seg.text)
        self.pm.extend(seg.pos_map[:-1])

    def build(self) -> Segment:
        if self.pm:
            line, col = self.pm[-1]
            end = (line + 1, 1) if self.chars[-1] == "\n" else (line, col + 1)
        else:
            end = (1, 1)
        return Segment("".join(self.chars), self.pm + [end], self.kind)


def compose(inner: Segment, outer: Segment) -> Segment:
    """``inner`` was cut from ``outer.text``; re-point its map at the original file."""
    pm = [outer.locate(l, c) for (l, c) in inner.pos_map]
    return Segment(inner.text, pm, inner.kind)


# --- prompt-ish name heuristics -------------------------------------------------------
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_NAME = re.compile(r"(prompt|instruction|system)")
_NOT = re.compile(r"(^|_)(path|paths|file|files|filename|url|uri|key|keys|name|names|id|ids|dir|type|role|"
                  r"kwargs|count|len|length|tokens|enabled|version|mode|flag)$|^(is|has|use|num)_")
_TEMPLATE_KEYS = {"template", "prompt_template"}


def snake(name: str) -> str:
    return _CAMEL.sub("_", name).lower().strip("\"' ")


def is_prompt_name(name: str, templates: bool = False) -> bool:
    s = snake(name)
    if templates and s in _TEMPLATE_KEYS:
        return True
    return bool(_NAME.search(s)) and not _NOT.search(s)


MIN_WORDS = 3


def keep(seg: Optional[Segment]) -> bool:
    """Skip empty strings and identifier-like values (file names, keys, ...)."""
    return seg is not None and seg.words() >= MIN_WORDS


SKIP_ROLES = {"assistant", "tool", "function", "model"}

Builder = Callable[[], Segment]
