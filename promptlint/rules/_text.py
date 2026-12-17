"""Text helpers shared by rules."""
from __future__ import annotations

import re
from typing import List, Tuple

_FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
_INLINE_CODE = re.compile(r"`[^`\n]+`")
_NOT_NL = re.compile(r"[^\n]")


def blank(s: str) -> str:
    """Replace every non-newline character with a space (keeps offsets)."""
    return _NOT_NL.sub(" ", s)


def scan_fences(text: str) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """Return (block spans, unclosed opening-fence line spans)."""
    spans: List[Tuple[int, int]] = []
    unclosed: List[Tuple[int, int]] = []
    offset = 0
    open_info = None  # (start, char, length, line_end)
    for line in text.split("\n"):
        end = offset + len(line)
        m = _FENCE.match(line.rstrip("\r"))
        if open_info is None:
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
                open_info = (offset, m.group(2)[0], len(m.group(2)), end)
        else:
            if m and m.group(2)[0] == open_info[1] and len(m.group(2)) >= open_info[2] and not m.group(3).strip():
                spans.append((open_info[0], end))
                open_info = None
        offset = end + 1
    if open_info is not None:
        spans.append((open_info[0], len(text)))
        unclosed.append((open_info[0], open_info[3]))
    return spans, unclosed


def mask_code(text: str) -> str:
    """Blank out fenced code blocks and inline code, preserving offsets."""
    spans, _ = scan_fences(text)
    out = text
    for a, b in reversed(spans):
        out = out[:a] + blank(out[a:b]) + out[b:]
    return _INLINE_CODE.sub(lambda m: blank(m.group(0)), out)


_SENTENCE = re.compile(r"[^\n]+?(?:[.!?]+(?=\s|$)|$)", re.M)
_LEAD = re.compile(r"^\s*(?:#{1,6}\s+|[-*+>]\s+|\d+[.)]\s+)*")


def sentences(text: str) -> List[Tuple[int, int]]:
    """Sentence spans (start, end) with list markers and whitespace trimmed."""
    out: List[Tuple[int, int]] = []
    for m in _SENTENCE.finditer(text):
        seg = m.group(0)
        lead = _LEAD.match(seg)
        a = m.start() + (lead.end() if lead else 0)
        b = m.end()
        while b > a and text[b - 1].isspace():
            b -= 1
        if b > a:
            out.append((a, b))
    return out


_ONLY_MARKERS = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|[-*+>][ \t]+|\d+[.)][ \t]+)*$")


def removal_span(text: str, a: int, b: int) -> Tuple[int, int]:
    """Widen [a, b) so that deleting it leaves tidy whitespace.

    A sentence alone on its line removes the whole line (including the newline); a sentence in the
    middle of a line also removes the spaces after it, or before it when it ends the line.
    """
    ls = text.rfind("\n", 0, a) + 1
    le = text.find("\n", b)
    if le == -1:
        le = len(text)
    before, after = text[ls:a], text[b:le]
    if _ONLY_MARKERS.match(before) and not after.strip():
        if le < len(text):
            return ls, le + 1
        return (max(ls - 1, 0) if ls > 0 else 0), le
    if after.strip():
        e = b
        while e < le and text[e] in " \t":
            e += 1
        return a, e
    s = a
    while s > ls and text[s - 1] in " \t":
        s -= 1
    return s, b
