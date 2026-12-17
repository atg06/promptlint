"""Structured document extractors: YAML, JSON (OpenAI chat format), Markdown frontmatter, ipynb."""
from __future__ import annotations

import re
from typing import List, Optional

from ._base import ExtractError, SegBuilder, Segment, Source, compose, keep
from ._json import parse_json
from ._tree import MapNode, Scalar, SeqNode, collect
from ._yaml import parse_yaml
from .python_ast import extract_python


def extract_yaml(text: str) -> List[Segment]:
    return collect(parse_yaml(text))


def extract_json(text: str) -> List[Segment]:
    return collect([parse_json(Source(text))])


_FENCE = re.compile(r"^(---|\.\.\.)[ \t]*$")


def extract_markdown(text: str) -> Optional[List[Segment]]:
    """Markdown with YAML frontmatter: prompt-like frontmatter keys plus the body.
    Returns None when there is no frontmatter (the file is then linted as plain text)."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip() != "---":
        return None
    close = None
    for i in range(1, len(lines)):
        if _FENCE.match(lines[i]):
            close = i
            break
    if close is None:
        return None
    segs: List[Segment] = []
    head = "\n".join(lines[:close + 1])
    try:
        segs.extend(collect(parse_yaml(head, Source(head))))
    except ExtractError:
        pass
    src = Source(text)
    body_start = src.starts[close + 1] if close + 1 < len(src.starts) else len(text)
    sb = SegBuilder(src, "markdown")
    sb.add(text[body_start:], body_start)
    body = sb.build()
    if body.text.strip():
        segs.append(body)
    segs.sort(key=lambda s: s.pos_map[0])
    return segs


def _cell_text(node) -> Optional[Segment]:
    if isinstance(node, Scalar):
        return node.segment() if node.is_str else None
    if isinstance(node, SeqNode):
        parts = [i.segment() for i in node.items if isinstance(i, Scalar) and i.is_str]
        if not parts:
            return None
        pm = [p for seg in parts for p in seg.pos_map[:-1]]
        text = "".join(seg.text for seg in parts)
        last = parts[-1]
        return Segment(text, pm + [last.pos_map[-1]], "ipynb")
    return None


def extract_ipynb(text: str) -> List[Segment]:
    root = parse_json(Source(text), "ipynb")
    if not isinstance(root, MapNode):
        raise ExtractError("not a notebook")
    cells = root.get("cells")
    if not isinstance(cells, SeqNode):
        raise ExtractError("notebook has no cells")
    out: List[Segment] = []
    for cell in cells.items:
        if not isinstance(cell, MapNode):
            continue
        kind_node = cell.get("cell_type")
        kind = kind_node.segment().text if isinstance(kind_node, Scalar) and kind_node.is_str else ""
        seg = _cell_text(cell.get("source"))
        if seg is None:
            continue
        if kind == "markdown":
            if keep(seg):
                out.append(seg)
        elif kind == "code":
            code = "\n".join("#" + ln[1:] if ln[:1] in ("%", "!") else ln for ln in seg.text.split("\n"))
            for inner in extract_python(code):
                out.append(compose(inner, seg))
    return out
