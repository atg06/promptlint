"""String literal scanners with source maps (JSON / YAML double and single quoted)."""
from __future__ import annotations

import unicodedata
from typing import Callable, Tuple

from ._base import ExtractError, SegBuilder, Segment, Source

_SIMPLE = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", '"': '"', "\\": "\\", "/": "/",
           "0": "\0", "a": "\a", "v": "\v", "e": "\x1b", " ": " ", "N": "\x85", "_": "\xa0",
           "L": "\u2028", "P": "\u2029"}
_HEX = "0123456789abcdefABCDEF"


def scan_double(src: Source, start: int) -> Tuple[int, Callable[[], Segment]]:
    """``src.text[start]`` is the opening ``"``. Returns (end offset exclusive, lazy builder)."""
    text = src.text
    i = start + 1
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\\":
            i += 2
        elif c == '"':
            end = i + 1
            return end, lambda: build_double(src, start + 1, end - 1)
        else:
            i += 1
    raise ExtractError("unterminated string at offset %d" % start)


def build_double(src: Source, a: int, b: int, kind: str = "") -> Segment:
    text = src.text
    sb = SegBuilder(src, kind)
    i = a
    while i < b:
        c = text[i]
        if c != "\\" or i + 1 >= b:
            sb.add_at(c, i)
            i += 1
            continue
        e = text[i + 1]
        if e == "\n":  # line continuation: drop break and leading blanks
            i += 2
            while i < b and text[i] in " \t":
                i += 1
            continue
        if e in "xuU":
            width = {"x": 2, "u": 4, "U": 8}[e]
            digits = text[i + 2:i + 2 + width]
            if len(digits) == width and all(d in _HEX for d in digits):
                cp = int(digits, 16)
                length = 2 + width
                if 0xD800 <= cp <= 0xDBFF and text.startswith("\\u", i + length):
                    lo = text[i + length + 2:i + length + 6]
                    if len(lo) == 4 and all(d in _HEX for d in lo) and 0xDC00 <= int(lo, 16) <= 0xDFFF:
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (int(lo, 16) - 0xDC00)
                        length += 6
                try:
                    sb.add_at(chr(cp), i)
                except (ValueError, OverflowError):
                    sb.add_at("\ufffd", i)
                i += length
                continue
        if e in _SIMPLE:
            sb.add_at(_SIMPLE[e], i)
        else:
            sb.add_at("\\" + e, i)
        i += 2
    return sb.build()


def scan_single(src: Source, start: int) -> Tuple[int, Callable[[], Segment]]:
    text = src.text
    i = start + 1
    n = len(text)
    while i < n:
        if text[i] == "'":
            if text.startswith("''", i):
                i += 2
                continue
            end = i + 1
            return end, lambda: build_single(src, start + 1, end - 1)
        i += 1
    raise ExtractError("unterminated string at offset %d" % start)


def build_single(src: Source, a: int, b: int, kind: str = "") -> Segment:
    text = src.text
    sb = SegBuilder(src, kind)
    i = a
    while i < b:
        if text.startswith("''", i):
            sb.add_at("'", i)
            i += 2
        else:
            sb.add_at(text[i], i)
            i += 1
    return sb.build()


def unicode_name(name: str) -> str:
    try:
        return unicodedata.lookup(name)
    except KeyError:
        return ""
