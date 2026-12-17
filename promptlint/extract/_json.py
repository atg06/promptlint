"""Position-aware strict JSON parser (the stdlib parser keeps no offsets)."""
from __future__ import annotations

import re
from typing import Tuple

from ._base import ExtractError, Source
from ._strscan import build_double, scan_double
from ._tree import MapNode, Scalar, SeqNode

_WS = re.compile(r"[ \t\r\n]*")
_NUM = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
_MAX_DEPTH = 200


def parse_json(src: Source, kind: str = "json"):
    text = src.text
    if text.startswith("\ufeff"):
        pos = 1
    else:
        pos = 0

    def ws(i: int) -> int:
        return _WS.match(text, i).end()

    def value(i: int, depth: int) -> Tuple[object, int]:
        if depth > _MAX_DEPTH:
            raise ExtractError("JSON nested too deeply")
        i = ws(i)
        if i >= len(text):
            raise ExtractError("unexpected end of JSON")
        c = text[i]
        if c == '"':
            end, _ = scan_double(src, i)
            a, b = i + 1, end - 1
            return Scalar(lambda: build_double(src, a, b, kind)), end
        if c == "{":
            items = []
            i = ws(i + 1)
            if text.startswith("}", i):
                return MapNode(items), i + 1
            while True:
                i = ws(i)
                if not text.startswith('"', i):
                    raise ExtractError("expected object key at offset %d" % i)
                kend, _ = scan_double(src, i)
                key = build_double(src, i + 1, kend - 1).text
                i = ws(kend)
                if not text.startswith(":", i):
                    raise ExtractError("expected ':' at offset %d" % i)
                val, i = value(i + 1, depth + 1)
                items.append((key, val))
                i = ws(i)
                if text.startswith(",", i):
                    i += 1
                    continue
                if text.startswith("}", i):
                    return MapNode(items), i + 1
                raise ExtractError("expected ',' or '}' at offset %d" % i)
        if c == "[":
            items = []
            i = ws(i + 1)
            if text.startswith("]", i):
                return SeqNode(items), i + 1
            while True:
                val, i = value(i, depth + 1)
                items.append(val)
                i = ws(i)
                if text.startswith(",", i):
                    i += 1
                    continue
                if text.startswith("]", i):
                    return SeqNode(items), i + 1
                raise ExtractError("expected ',' or ']' at offset %d" % i)
        for lit in ("true", "false", "null"):
            if text.startswith(lit, i):
                return Scalar(lambda: None, is_str=False), i + len(lit)  # type: ignore[arg-type]
        m = _NUM.match(text, i)
        if m:
            return Scalar(lambda: None, is_str=False), m.end()  # type: ignore[arg-type]
        raise ExtractError("unexpected character at offset %d" % i)

    root, end = value(pos, 0)
    if ws(end) != len(text):
        raise ExtractError("trailing data after JSON value")
    return root
