from __future__ import annotations

import re
from typing import List, Tuple

from ..models import Fix, Severity, TextEdit
from .base import Rule
from ._text import blank, scan_fences

_VAR = re.compile(
    r"\{\{.+?\}\}"
    r"|\$\{[A-Za-z_][\w.]*\}"
    r"|(?<![{$\w])\{[A-Za-z_][\w.]*\}(?!\})"
    r"|(?<![\w$])\$[A-Za-z_]\w*")
_JINJA_STMT = re.compile(r"\{%.*?%\}|\{#.*?#\}", re.S)
_TAG = re.compile(r"<(/?)([A-Za-z][\w:.-]*)(?:\s+[\w:.-]+=(?:\"[^\"]*\"|'[^']*'|[^\s>\"']+))*\s*(/?)>")
_VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}
_TRIPLE = re.compile(r"(\"\"\"|''')(.*?)\1", re.S)
_INLINE = re.compile(r"`[^`\n]+`")


def _regions(text: str) -> List[Tuple[int, int]]:
    regs: List[Tuple[int, int]] = list(scan_fences(text)[0])
    regs += [m.span() for m in _TRIPLE.finditer(text)]
    regs += [m.span() for m in _INLINE.finditer(text)]
    stack: List[Tuple[str, int]] = []
    for m in _TAG.finditer(text):
        name = m.group(2)
        if m.group(3) or name.lower() in _VOID:
            continue
        if not m.group(1):
            stack.append((name, m.end()))
        else:
            for i in range(len(stack) - 1, -1, -1):
                if stack[i][0] == name:
                    regs.append((stack[i][1], m.start()))
                    del stack[i:]
                    break
    return regs


class UnsafeInterpolation(Rule):
    id = "PL004"
    name = "unsafe-interpolation"
    description = ("Flags template variables ({{x}}, {x}, ${x}, $x) that follow instructions but are not "
                   "wrapped in delimiters such as XML tags, triple quotes or code fences.")
    default_severity = Severity.WARNING
    rationale = ("Untrusted text pasted straight after the instructions can pose as new instructions "
                 "(prompt injection). Delimiters mark where data begins and ends.")
    bad = "Summarize the following text: {{user_text}}"
    good = "Summarize the text inside the <document> tags.\n<document>\n{{user_text}}\n</document>"
    options = {
        "min_preceding_words": (3, "Only flag variables preceded by at least this many words of instructions."),
        "ignore": ([], "Variable names (without braces or $) that are trusted and never flagged."),
    }

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        text = prompt.text
        regions = _regions(text)
        ignore = set(opts["ignore"])
        # Text with template syntax removed, used to count preceding instruction words.
        stripped = _JINJA_STMT.sub(lambda m: blank(m.group(0)), text)
        stripped = _VAR.sub(lambda m: blank(m.group(0)), stripped)
        out = []
        for m in _VAR.finditer(text):
            if _JINJA_STMT.match(text, m.start()):
                continue
            raw = m.group(0)
            name = re.sub(r"[{}$\s]", "", raw)
            if name in ignore:
                continue
            if any(a <= m.start() and m.end() <= b for a, b in regions):
                continue
            before = len(re.findall(r"[A-Za-z]{2,}", stripped[:m.start()]))
            if before < int(opts["min_preceding_words"]):
                continue
            out.append(self.make(
                prompt, m.start(), m.end(),
                'Template variable "%s" is interpolated without delimiters (prompt-injection risk).' % raw,
                "Wrap it, e.g. <input>%s</input> or a fenced block, and tell the model it is data." % raw,
                Fix([TextEdit(m.start(), m.end(), "<data>%s</data>" % raw)],
                    "Wrap %s in <data> tags" % raw)))
        return out
