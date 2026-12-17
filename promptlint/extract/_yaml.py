"""YAML front end (OZ-028).

``parse_yaml`` builds the tiny document tree used by the extractors. It uses PyYAML (composer
only, for structure and robustness) when it is installed and falls back to a zero-dependency
minimal parser that understands block/flow mappings and sequences, plain/quoted scalars, block
scalars (``|`` and ``>``), comments, anchors/tags (ignored) and multiple documents.
Scalar text is always mapped back to the original line/column.
"""
from __future__ import annotations

import re
from typing import Callable, List, Optional, Tuple

from ._base import ExtractError, SegBuilder, Segment, Source
from ._strscan import build_double, build_single, scan_double, scan_single
from ._tree import MapNode, Scalar, SeqNode

USE_PYYAML = True  # tests flip this to exercise the built-in parser

_NONSTR = re.compile(
    r"^(?:~|null|true|false|yes|no|on|off|[-+]?\d[\d_]*|[-+]?(?:\d[\d_]*)?\.\d+(?:[eE][-+]?\d+)?|"
    r"0x[0-9a-fA-F]+|0o[0-7]+|\.inf|\.nan|-\.inf)$", re.I)
_COMMENT = re.compile(r"\s#")
_HEADER = re.compile(r"([|>])([+-]?)([1-9]?)([+-]?)\s*(#.*)?$")


def _null() -> Scalar:
    return Scalar(lambda: None, is_str=False)  # type: ignore[arg-type,return-value]


def _is_str_plain(text: str) -> bool:
    t = text.strip()
    return bool(t) and not _NONSTR.match(t) and t[0] not in "*"


class _Min:
    def __init__(self, src: Source) -> None:
        self.src = src
        self.lines = src.text.split("\n")
        self.n = len(self.lines)

    # -- line helpers --------------------------------------------------------------
    def indent_of(self, i: int) -> int:
        line = self.lines[i]
        ind = len(line) - len(line.lstrip(" "))
        if line[ind:ind + 1] == "\t" and line.strip():
            raise ExtractError("tab in indentation on line %d" % (i + 1))
        return ind

    def blank(self, i: int) -> bool:
        s = self.lines[i].strip()
        return s == "" or s.startswith("#")

    def next_content(self, i: int) -> int:
        while i < self.n and self.blank(i):
            i += 1
        return i

    def is_term(self, i: int) -> bool:
        line = self.lines[i]
        return (line.startswith("---") or line.startswith("...")) and (len(line) == 3 or line[3] in " \t\r")

    @staticmethod
    def seq_entry(content: str) -> bool:
        return content.startswith("-") and (len(content) == 1 or content[1] in " \t")

    # -- entry ---------------------------------------------------------------------
    def parse_stream(self) -> List[object]:
        roots: List[object] = []
        i = 0
        while True:
            i = self.next_content(i)
            if i >= self.n:
                return roots
            if self.is_term(i):
                rest = self.lines[i][3:]
                if self.lines[i].startswith("...") or not rest.strip() or rest.strip().startswith("#"):
                    i += 1
                    continue
                self.lines[i] = "   " + rest
            if self.lines[i].startswith("%"):
                i += 1
                continue
            node, j = self.parse_block(i, -1)
            if j <= i:
                raise ExtractError("no progress at line %d" % (i + 1))
            roots.append(node)
            i = j

    def parse_block(self, i: int, parent: int):
        ind = self.indent_of(i)
        content = self.lines[i][ind:]
        if self.seq_entry(content):
            return self.parse_seq(i, ind)
        if self.split_key(i, ind) is not None:
            return self.parse_map(i, ind)
        return self.parse_value(i, ind, parent)

    def split_key(self, i: int, col: int) -> Optional[Tuple[str, int]]:
        line = self.lines[i]
        if col >= len(line):
            return None
        c = line[col]
        if c in "\"'":
            j = col + 1
            while j < len(line):
                if c == '"' and line[j] == "\\":
                    j += 2
                    continue
                if line[j] == c:
                    if c == "'" and line.startswith("''", j):
                        j += 2
                        continue
                    break
                j += 1
            else:
                return None
            k = j + 1
            while k < len(line) and line[k] in " \t":
                k += 1
            if line.startswith(":", k) and (k + 1 == len(line) or line[k + 1] in " \t\r"):
                return line[col + 1:j], k + 1
            return None
        if c in "[{|>%@`#*!&?":
            return None
        m = re.compile(r":(?=\s|$)").search(line, col)
        if not m:
            return None
        cm = _COMMENT.search(line, col)
        if cm and cm.start() < m.start():
            return None
        return line[col:m.start()].rstrip(), m.end()

    @staticmethod
    def skip_props(line: str, vc: int) -> int:
        while vc < len(line) and line[vc] in "&!":
            while vc < len(line) and line[vc] not in " \t":
                vc += 1
            while vc < len(line) and line[vc] in " \t":
                vc += 1
        return vc

    # -- collections ---------------------------------------------------------------
    def parse_map(self, i: int, ind: int):
        items: List[Tuple[str, object]] = []
        while True:
            line = self.lines[i]
            sk = self.split_key(i, ind)
            if sk is None:
                raise ExtractError("expected mapping key on line %d" % (i + 1))
            key, vcol = sk
            vc = vcol
            while vc < len(line) and line[vc] in " \t":
                vc += 1
            vc = self.skip_props(line, vc)
            if vc >= len(line) or line[vc] == "#" or not line[vc:].strip():
                j = self.next_content(i + 1)
                node = None
                nxt = i + 1
                if j < self.n and not self.is_term(j):
                    jind = self.indent_of(j)
                    if jind > ind:
                        node, nxt = self.parse_block(j, ind)
                    elif jind == ind and self.seq_entry(self.lines[j][jind:]):
                        node, nxt = self.parse_seq(j, ind)
                items.append((key, node if node is not None else _null()))
                i = nxt
            else:
                node, i = self.parse_value(i, vc, ind)
                items.append((key, node))
            j = self.next_content(i)
            if j >= self.n or self.is_term(j):
                return MapNode(items), j
            jind = self.indent_of(j)
            if jind == ind and self.split_key(j, ind) is not None:
                i = j
                continue
            if jind > ind:
                raise ExtractError("unexpected indentation on line %d" % (j + 1))
            return MapNode(items), j

    def parse_seq(self, i: int, ind: int):
        items: List[object] = []
        while True:
            line = self.lines[i]
            vc = ind + 1
            while vc < len(line) and line[vc] in " \t":
                vc += 1
            if vc >= len(line) or line[vc] == "#":
                j = self.next_content(i + 1)
                if j < self.n and not self.is_term(j) and self.indent_of(j) > ind:
                    node, i = self.parse_block(j, ind)
                else:
                    node, i = _null(), i + 1
            else:
                self.lines[i] = " " * vc + line[vc:]
                node, i = self.parse_block(i, ind)
            items.append(node)
            j = self.next_content(i)
            if j >= self.n or self.is_term(j):
                return SeqNode(items), j
            jind = self.indent_of(j)
            if jind == ind and self.seq_entry(self.lines[j][jind:]):
                i = j
                continue
            if jind > ind:
                raise ExtractError("unexpected indentation on line %d" % (j + 1))
            return SeqNode(items), j

    # -- scalars -------------------------------------------------------------------
    def parse_value(self, i: int, col: int, parent: int):
        line = self.lines[i]
        c = line[col]
        src = self.src
        off = src.starts[i] + col
        if c in "|>":
            return self.block_scalar(i, col, parent)
        if c == '"':
            end, make = scan_double(src, off)
            return Scalar(make), src.pos(end - 1)[0]
        if c == "'":
            end, make = scan_single(src, off)
            return Scalar(make), src.pos(end - 1)[0]
        if c in "[{":
            node, end = self.flow(off)
            return node, src.pos(max(end - 1, 0))[0]
        return self.plain(i, col, parent)

    def plain(self, i: int, col: int, parent: int):
        src = self.src
        first = self.lines[i][col:]
        cm = _COMMENT.search(first)
        ended = cm is not None
        if cm:
            first = first[:cm.start()]
        first = first.rstrip()
        parts = [(i, col, first)]
        j = i + 1
        while not ended:
            k = j
            while k < self.n and not self.lines[k].strip():
                k += 1
            if k >= self.n or self.is_term(k):
                break
            kind = self.indent_of(k)
            if kind <= parent or self.lines[k].lstrip().startswith("#"):
                break
            for b in range(j, k):
                parts.append((b, 0, ""))
            t = self.lines[k][kind:]
            cm = _COMMENT.search(t)
            if cm:
                t = t[:cm.start()]
                ended = True
            parts.append((k, kind, t.rstrip()))
            j = k + 1
        is_str = _is_str_plain(first) if len(parts) == 1 else True

        def make() -> Segment:
            sb = SegBuilder(src, "yaml")
            for idx, (ln, cl, t) in enumerate(parts):
                if idx:
                    pl, pc, pt = parts[idx - 1]
                    sb.add_at("\n", src.starts[pl] + pc + len(pt))
                sb.add(t, src.starts[ln] + cl)
            return sb.build()

        return Scalar(make, is_str), j

    def block_scalar(self, i: int, col: int, parent: int):
        src = self.src
        m = _HEADER.match(self.lines[i][col:])
        if not m:
            raise ExtractError("bad block scalar header on line %d" % (i + 1))
        keep_trailing = "+" in (m.group(2) + m.group(4))
        j = i + 1
        if m.group(3):
            bi = max(parent, 0) + int(m.group(3))
        else:
            k = j
            while k < self.n and not self.lines[k].strip():
                k += 1
            bi = self.indent_of(k) if k < self.n else 0
            if k >= self.n or bi <= parent or (bi == 0 and self.is_term(k)):
                return Scalar(lambda: Segment("", [(i + 1, 1)], "yaml")), j
        body: List[int] = []
        while j < self.n:
            line = self.lines[j]
            if line.strip() == "":
                body.append(j)
            elif self.indent_of(j) >= bi and not (bi == 0 and self.is_term(j)):
                body.append(j)
            else:
                break
            j += 1
        nxt = j
        if not keep_trailing:
            while body and self.lines[body[-1]].strip() == "":
                body.pop()

        def make() -> Segment:
            sb = SegBuilder(src, "yaml")
            for idx, ln in enumerate(body):
                line = self.lines[ln]
                if idx:
                    sb.add_at("\n", src.starts[body[idx - 1]] + len(self.lines[body[idx - 1]]))
                sb.add(line[bi:], src.starts[ln] + min(bi, len(line)))
            return sb.build()

        return Scalar(make), nxt

    # -- flow collections ----------------------------------------------------------
    def flow(self, off: int):
        src = self.src
        text = src.text
        n = len(text)

        def ws(i: int) -> int:
            while i < n:
                if text[i] in " \t\r\n":
                    i += 1
                elif text[i] == "#" and (i == 0 or text[i - 1] in " \t\n"):
                    e = text.find("\n", i)
                    i = n if e < 0 else e
                else:
                    break
            return i

        def scalar(i: int, in_key: bool):
            c = text[i] if i < n else ""
            if c == '"':
                end, make = scan_double(src, i)
                return Scalar(make), end
            if c == "'":
                end, make = scan_single(src, i)
                return Scalar(make), end
            j = i
            while j < n and text[j] not in ",]}\n":
                if text[j] == ":" and (j + 1 >= n or text[j + 1] in " \t\n,]}"):
                    break
                if text[j] == "#" and text[j - 1] in " \t":
                    break
                j += 1
            raw = text[i:j].rstrip()
            a = i

            def make() -> Segment:
                sb = SegBuilder(src, "yaml")
                sb.add(raw, a)
                return sb.build()

            return Scalar(make, _is_str_plain(raw)), i + len(raw)

        def node(i: int):
            i = ws(i)
            if i >= n:
                raise ExtractError("unterminated flow collection")
            c = text[i]
            if c == "[":
                items: List[object] = []
                i = ws(i + 1)
                while True:
                    if i >= n:
                        raise ExtractError("unterminated flow sequence")
                    if text[i] == "]":
                        return SeqNode(items), i + 1
                    val, i = node(i)
                    items.append(val)
                    i = ws(i)
                    if i < n and text[i] == ",":
                        i = ws(i + 1)
            if c == "{":
                pairs: List[Tuple[str, object]] = []
                i = ws(i + 1)
                while True:
                    if i >= n:
                        raise ExtractError("unterminated flow mapping")
                    if text[i] == "}":
                        return MapNode(pairs), i + 1
                    k, i = scalar(i, True)
                    i = ws(i)
                    val: object = _null()
                    if i < n and text[i] == ":":
                        if ws(i + 1) < n and text[ws(i + 1)] not in ",}":
                            val, i = node(i + 1)
                        else:
                            i = ws(i + 1)
                    pairs.append((k.segment().text, val))
                    i = ws(i)
                    if i < n and text[i] == ",":
                        i = ws(i + 1)
            return scalar(i, False)

        return node(off)


# --- PyYAML bridge -----------------------------------------------------------------
def _align(src: Source, start: int, end: int, value: str, kind: str = "yaml") -> Segment:
    """Map decoded plain/block scalar text back onto its source region (greedy alignment)."""
    text = src.text
    sb = SegBuilder(src, kind)
    j = start
    for ch in value:
        k = j
        while k < end and text[k] != ch and text[k] in " \t\r\n":
            k += 1
        if k < end and text[k] == ch:
            sb.add_at(ch, k)
            j = k + 1
        else:
            sb.add_at(ch, min(j, max(end - 1, start)))
    return sb.build()


def _from_pyyaml(text: str, src: Source) -> List[object]:
    import yaml  # type: ignore

    done = {}

    def conv(n):
        if id(n) in done:
            return done[id(n)]
        if isinstance(n, yaml.ScalarNode):
            a, b, style, value = n.start_mark.index, n.end_mark.index, n.style, n.value
            is_str = n.tag == "tag:yaml.org,2002:str"

            def make(a=a, b=b, style=style, value=value) -> Segment:
                try:
                    if style == '"':
                        seg = build_double(src, a + 1, scan_double(src, a)[0] - 1, "yaml")
                    elif style == "'":
                        seg = build_single(src, a + 1, scan_single(src, a)[0] - 1, "yaml")
                    else:
                        seg = None
                except ExtractError:
                    seg = None
                if seg is not None and seg.text == value:
                    return seg
                s = a
                if style in ("|", ">"):
                    nl = src.text.find("\n", a)
                    s = b if nl < 0 else nl + 1
                return _align(src, s, b, value)

            res: object = Scalar(make, is_str)
        elif isinstance(n, yaml.MappingNode):
            res = MapNode([])
            done[id(n)] = res
            res.items = [(k.value if isinstance(k, yaml.ScalarNode) else "", conv(v)) for k, v in n.value]
        else:
            res = SeqNode([])
            done[id(n)] = res
            res.items = [conv(v) for v in n.value]
        done[id(n)] = res
        return res

    return [conv(d) for d in yaml.compose_all(text, Loader=yaml.SafeLoader) if d is not None]


def parse_yaml(text: str, src: Optional[Source] = None) -> List[object]:
    """Parse ``text`` into document trees. Raises ExtractError if neither parser accepts it."""
    src = src or Source(text)
    if USE_PYYAML:
        try:
            import yaml  # type: ignore  # noqa: F401
        except ImportError:
            pass
        else:
            try:
                return _from_pyyaml(text, src)
            except Exception:  # YAMLError or unexpected shapes: try the built-in parser
                pass
    try:
        return _Min(src).parse_stream()
    except ExtractError:
        raise
    except Exception as exc:  # defensive: never crash the linter on odd input
        raise ExtractError("yaml: %s" % exc)
