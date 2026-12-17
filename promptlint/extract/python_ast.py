"""Python extractor (OZ-028): finds prompt strings with the ``ast`` module.

Extracted: string values assigned to names/attributes/keys/keyword arguments/parameter
defaults whose name contains ``prompt``, ``instruction`` or ``system`` (``SYSTEM_PROMPT``,
``cfg["system_prompt"]``, ``Agent(instructions=...)``), plus ``{"role": ..., "content": ...}``
chat messages (assistant/tool turns are skipped). Concatenations, ``.format()``/``.strip()``
calls, ``textwrap.dedent()`` and conditional expressions are looked through. F-string fields
become ``{name}`` placeholders (``{expr}`` is reduced to its first identifier) so template rules
such as PL004 still see them; ``.format`` fields stay as written. Strings with fewer than three
words are ignored (file names, keys), and files without prompts yield no segments at all.
"""
from __future__ import annotations

import ast
import re
from typing import Dict, List, Optional, Tuple

from ._base import SKIP_ROLES, SegBuilder, Segment, Source, is_prompt_name, keep

_LIT = re.compile(r"([rRbBuUfF]{0,3})(\"\"\"|'''|\"|')")
_SIMPLE = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v",
           "\\": "\\", "'": "'", '"': '"'}
_DOTTED = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$")
_WRAP_ATTRS = {"format", "strip", "lstrip", "rstrip", "replace", "lower", "upper", "format_map", "join"}
_WRAP_FUNCS = {"dedent", "cleandoc", "Template", "PromptTemplate", "from_template", "SystemMessage",
               "HumanMessage", "SystemMessagePromptTemplate", "HumanMessagePromptTemplate",
               "ChatPromptTemplate"}


# --- literal decoding --------------------------------------------------------------
def _skip_field(text: str, k: int, limit: int) -> int:
    """``text[k] == '{'`` opens an f-string field; return the offset just past its ``}``."""
    depth = 0
    brackets = 0
    in_spec = False
    n = min(limit, len(text))
    while k < n:
        ch = text[k]
        if ch == "{":
            depth += 1
            in_spec = False if depth > 1 else in_spec
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return k + 1
        elif ch in "([":
            brackets += 1
        elif ch in ")]":
            brackets -= 1
        elif ch == ":" and depth == 1 and brackets <= 0:
            in_spec = True
        elif ch in "\"'" and not in_spec:
            q = ch
            trip = text.startswith(q * 3, k)
            k += 3 if trip else 1
            while k < n:
                if text[k] == "\\":
                    k += 2
                    continue
                if (trip and text.startswith(q * 3, k)) or (not trip and text[k] == q):
                    k += 3 if trip else 1
                    break
                k += 1
            continue
        k += 1
    raise ValueError("unterminated f-string field")


def _find_end(text: str, k: int, q: str, raw: bool, fs: bool, limit: int) -> int:
    while k < limit:
        ch = text[k]
        if ch == "\\":
            if fs and not raw and text.startswith("\\N{", k):
                k = text.index("}", k) + 1
            else:
                k += 2
            continue
        if fs and ch == "{":
            if text.startswith("{{", k):
                k += 2
            else:
                k = _skip_field(text, k, limit)
            continue
        if text.startswith(q, k):
            return k
        k += 1
    raise ValueError("unterminated string")


def _escape(text: str, k: int) -> Tuple[str, int]:
    c = text[k + 1] if k + 1 < len(text) else ""
    if c == "\n":
        return "", 2
    if c in _SIMPLE:
        return _SIMPLE[c], 2
    if c in "01234567":
        m = re.compile(r"[0-7]{1,3}").match(text, k + 1)
        return chr(int(m.group(0), 8)), 1 + len(m.group(0))
    if c in "xuU":
        width = {"x": 2, "u": 4, "U": 8}[c]
        digits = text[k + 2:k + 2 + width]
        if len(digits) == width and re.fullmatch(r"[0-9a-fA-F]+", digits):
            try:
                return chr(int(digits, 16)), 2 + width
            except (ValueError, OverflowError):
                pass
    if c == "N" and text.startswith("{", k + 2):
        close = text.find("}", k)
        if close > 0:
            from ._strscan import unicode_name
            ch = unicode_name(text[k + 3:close])
            if ch:
                return ch, close + 1 - k
    return "\\" + c, 2


def _field_name(src_text: str) -> str:
    depth = 0
    quote = ""
    cut = len(src_text)
    for i, ch in enumerate(src_text):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and (ch == ":" or (ch == "!" and src_text[i + 1:i + 2] != "=")):
            cut = i
            break
    expr = src_text[:cut].strip()
    if expr.endswith("=") and not expr.endswith(("==", "!=", "<=", ">=")):
        expr = expr[:-1].rstrip()
    if _DOTTED.match(expr):
        return expr
    m = re.search(r"[A-Za-z_]\w*", expr)
    return m.group(0) if m else "expr"


def _decode(sb: SegBuilder, text: str, j: int, end: int, raw: bool, fs: bool) -> None:
    k = j
    while k < end:
        ch = text[k]
        if ch == "\\" and not raw:
            dec, ln = _escape(text, k)
            sb.add_at(dec, k)
            k += ln
        elif fs and ch == "{":
            if text.startswith("{{", k):
                sb.add_at("{", k)
                k += 2
            else:
                fe = _skip_field(text, k, end)
                sb.add_synth("{" + _field_name(text[k + 1:fe - 1]) + "}", k)
                k = fe
        elif fs and ch == "}" and text.startswith("}}", k):
            sb.add_at("}", k)
            k += 2
        else:
            sb.add_at(ch, k)
            k += 1


def _build(src: Source, a: int, b: int) -> Optional[Segment]:
    text = src.text
    sb = SegBuilder(src, "python")
    i = a
    found = False
    try:
        while i < b:
            if text[i] == "#":
                nl = text.find("\n", i, b)
                i = b if nl < 0 else nl
                continue
            m = _LIT.match(text, i)
            if m is None:
                i += 1
                continue
            prefix = m.group(1).lower()
            q = m.group(2)
            body = m.end()
            end = _find_end(text, body, q, "r" in prefix, "f" in prefix, b)
            _decode(sb, text, body, end, "r" in prefix, "f" in prefix)
            found = True
            i = end + len(q)
    except (ValueError, IndexError):
        return None
    return sb.build() if found else None


# --- AST traversal -----------------------------------------------------------------
def _strnodes(node) -> List[ast.AST]:
    if isinstance(node, ast.Constant):
        return [node] if isinstance(node.value, str) else []
    if isinstance(node, ast.JoinedStr):
        return [node]
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Add):
            return _strnodes(node.left) + _strnodes(node.right)
        if isinstance(node.op, ast.Mod):
            return _strnodes(node.left)
        return []
    if isinstance(node, ast.IfExp):
        return _strnodes(node.body) + _strnodes(node.orelse)
    if isinstance(node, (ast.List, ast.Tuple)):
        return [s for e in node.elts for s in _strnodes(e)]
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in _WRAP_ATTRS:
            return _strnodes(f.value)
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        if name in _WRAP_FUNCS:
            out: List[ast.AST] = []
            for a in node.args[:1]:
                out += _strnodes(a)
            for kw in node.keywords:
                if kw.arg in ("template", "content", "prompt", "text"):
                    out += _strnodes(kw.value)
            return out
    return []


def _target_name(t) -> Optional[str]:
    if isinstance(t, ast.Name):
        return t.id
    if isinstance(t, ast.Attribute):
        return t.attr
    if isinstance(t, ast.Subscript):
        sl = t.slice
        sl = getattr(sl, "value", sl) if not isinstance(sl, ast.Constant) else sl
        if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
            return sl.value
    return None


def _const_str(node) -> Optional[str]:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _candidates(tree: ast.AST) -> List[ast.AST]:
    found: Dict[Tuple[int, int], ast.AST] = {}

    def add(nodes) -> None:
        for n in nodes:
            found.setdefault((n.lineno, n.col_offset), n)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if any((_target_name(t) is not None and is_prompt_name(_target_name(t))) for t in node.targets):
                add(_strnodes(node.value))
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            name = _target_name(node.target)
            if name and is_prompt_name(name) and node.value is not None:
                add(_strnodes(node.value))
        elif isinstance(node, ast.Dict):
            kv = {}
            for k, v in zip(node.keys, node.values):
                ks = _const_str(k) if k is not None else None
                if ks is None:
                    continue
                kv[ks] = v
                if is_prompt_name(ks):
                    add(_strnodes(v))
            if "role" in kv and "content" in kv:
                role = (_const_str(kv["role"]) or "").lower()
                if role not in SKIP_ROLES:
                    content = kv["content"]
                    add(_strnodes(content))
                    if isinstance(content, (ast.List, ast.Tuple)):  # content parts
                        for part in content.elts:
                            if isinstance(part, ast.Dict):
                                for pk, pv in zip(part.keys, part.values):
                                    if _const_str(pk) == "text":
                                        add(_strnodes(pv))
        elif isinstance(node, ast.Call):
            kws = {kw.arg: kw.value for kw in node.keywords if kw.arg}
            for name, v in kws.items():
                if is_prompt_name(name):
                    add(_strnodes(v))
            if "role" in kws and "content" in kws and (_const_str(kws["role"]) or "").lower() not in SKIP_ROLES:
                add(_strnodes(kws["content"]))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = node.args
            pos = list(a.posonlyargs) + list(a.args)
            for arg, default in zip(pos[len(pos) - len(a.defaults):], a.defaults):
                if is_prompt_name(arg.arg):
                    add(_strnodes(default))
            for arg, default in zip(a.kwonlyargs, a.kw_defaults):
                if default is not None and is_prompt_name(arg.arg):
                    add(_strnodes(default))
    return [found[k] for k in sorted(found)]


def extract_python(text: str) -> List[Segment]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    src = Source(text)
    segments: List[Segment] = []
    for node in _candidates(tree):
        end_line = getattr(node, "end_lineno", None)
        if end_line is None:
            continue
        a = src.offset(node.lineno, _col(src, node.lineno, node.col_offset) + 1)
        b = src.offset(end_line, _col(src, end_line, node.end_col_offset) + 1)
        seg = _build(src, a, b)
        if keep(seg):
            segments.append(seg)  # type: ignore[arg-type]
    return segments


def _col(src: Source, line: int, byte_col: int) -> int:
    """AST columns are UTF-8 byte offsets; convert to character offsets."""
    start = src.starts[line - 1]
    end = src.starts[line] - 1 if line < len(src.starts) else len(src.text)
    row = src.text[start:end]
    if row.isascii():
        return byte_col
    return len(row.encode("utf-8")[:byte_col].decode("utf-8", "ignore"))
