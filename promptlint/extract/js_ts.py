"""TypeScript / JavaScript extractor (OZ-028, regex based).

Finds ``const systemPrompt = `...```, ``instructions: "..."`` and chat ``{ role, content: `...` }``
values whose name contains ``prompt``/``instruction``/``system``. Template literals keep ``${name}``
placeholders (complex expressions are reduced to ``${firstIdentifier}``), tagged templates and
``dedent(`...`)`` wrappers are looked through. No JS parser is involved, so unusual syntax can be
missed; it never raises.
"""
from __future__ import annotations

import re
from typing import List, Optional

from ._base import SKIP_ROLES, SegBuilder, Segment, Source, is_prompt_name, keep, snake

_CAND = re.compile(
    r"""(?P<name>[A-Za-z_$][\w$]*|"[^"\n]*"|'[^'\n]*')\s*(?::\s*[\w.<>\[\]| ]+?\s*)?(?<![=!<>])(?:=|:)(?!=)\s*"""
    r"""(?:[A-Za-z_$][\w$.]*\s*\(?\s*)?(?P<q>[`"'])""")
_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_DOTTED = re.compile(r"[A-Za-z_$][\w$]*(?:\??\.[A-Za-z_$][\w$]*)*$")
_ROLE = re.compile(r"""\brole\b\s*:\s*["'`](\w+)["'`]""")


def _skip_expr(text: str, k: int) -> int:
    """``text[k]`` is ``{`` of ``${``; return the offset past the matching ``}``."""
    depth = 0
    n = len(text)
    while k < n:
        ch = text[k]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return k + 1
        elif ch in "\"'`":
            q = ch
            k += 1
            while k < n and text[k] != q:
                if text[k] == "\\":
                    k += 1
                elif q == "`" and text.startswith("${", k):
                    k = _skip_expr(text, k + 1) - 1
                k += 1
        k += 1
    raise ValueError("unterminated ${")


def _literal(src: Source, start: int) -> Optional[tuple]:
    """Decode the literal opening at ``start``; returns (Segment, end offset)."""
    text = src.text
    q = text[start]
    sb = SegBuilder(src, "js")
    k = start + 1
    n = len(text)
    try:
        while k < n:
            ch = text[k]
            if ch == q:
                return sb.build(), k + 1
            if ch == "\\":
                e = text[k + 1:k + 2]
                if e == "\n":
                    k += 2
                    continue
                if e == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", text[k + 2:k + 4]):
                    sb.add_at(chr(int(text[k + 2:k + 4], 16)), k)
                    k += 4
                    continue
                if e == "u":
                    m = re.compile(r"u\{([0-9a-fA-F]+)\}|u([0-9a-fA-F]{4})").match(text, k + 1)
                    if m:
                        sb.add_at(chr(int(m.group(1) or m.group(2), 16)), k)
                        k = m.end()
                        continue
                sb.add_at(_ESC.get(e, e), k)
                k += 2
            elif q == "`" and ch == "$" and text.startswith("{", k + 1):
                end = _skip_expr(text, k + 1)
                expr = text[k + 2:end - 1].strip()
                if not _DOTTED.match(expr):
                    m = _IDENT.search(expr)
                    expr = m.group(0) if m else "expr"
                sb.add_synth("${" + expr.replace("?.", ".") + "}", k)
                k = end
            elif ch == "\n" and q != "`":
                return None
            else:
                sb.add_at(ch, k)
                k += 1
    except ValueError:
        return None
    return None


def extract_js(text: str) -> List[Segment]:
    src = Source(text)
    out: List[Segment] = []
    pos = 0
    while True:
        m = _CAND.search(text, pos)
        if m is None:
            break
        pos = m.end() - 1
        name = m.group("name").strip("\"'")
        ok = is_prompt_name(name, templates=False)
        if not ok and snake(name) == "content":
            # chat message: look back to the opening brace of this object for role: "..."
            head = text[max(0, text.rfind("{", 0, m.start())):m.start()]
            rm = _ROLE.search(head)
            ok = rm is not None and rm.group(1).lower() not in SKIP_ROLES
        if not ok:
            pos = m.end()
            continue
        res = _literal(src, m.end() - 1)
        if res is None:
            pos = m.end()
            continue
        seg, end = res
        pos = end
        if keep(seg):
            out.append(seg)
    return out
