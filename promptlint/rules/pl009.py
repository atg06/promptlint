from __future__ import annotations

import re
from typing import List, Tuple

from ..models import Severity
from ._text import blank, mask_code, scan_fences
from .base import Rule

_TAG = re.compile(r"<(/?)([A-Za-z][\w:.-]*)(?:\s+[\w:.-]+=(?:\"[^\"]*\"|'[^']*'|[^\s>\"']+))*\s*(/?)>")
_VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)


class UnclosedTag(Rule):
    id = "PL009"
    name = "unclosed-tag"
    description = "Flags unbalanced XML-style tags and unclosed code fences."
    default_severity = Severity.ERROR
    rationale = ("Broken delimiters make it unclear where data ends and instructions resume, "
                 "and often swallow the rest of the prompt.")
    bad = "<context>\nSome background\n"
    good = "<context>\nSome background\n</context>"

    def check(self, prompt, options=None):
        out = []
        _, unclosed = scan_fences(prompt.text)
        for a, b in unclosed:
            out.append(self.make(prompt, a, b, "Code fence is never closed.", "Add a closing fence."))
        text = mask_code(prompt.text)
        text = _HTML_COMMENT.sub(lambda m: blank(m.group(0)), text)
        stack: List[Tuple[str, int, int]] = []
        for m in _TAG.finditer(text):
            name = m.group(2)
            if m.group(3) or name.lower() in _VOID:
                continue
            ls = text.rfind("\n", 0, m.start()) + 1
            le = text.find("\n", m.end())
            le = len(text) if le == -1 else le
            before, after = text[ls:m.start()].strip(), text[m.end():le]
            if not m.group(1):
                # A tag mentioned mid-sentence ("inside the <x> tags") is prose, not markup.
                if before and after.strip() and ("</%s>" % name) not in after:
                    continue
                stack.append((name, m.start(), m.end()))
                continue
            idx = next((i for i in range(len(stack) - 1, -1, -1) if stack[i][0] == name), None)
            if idx is None:
                if before:
                    continue
                out.append(self.make(prompt, m.start(), m.end(), "Unexpected closing tag </%s>." % name,
                                     "Remove it or add the matching opening tag."))
                continue
            for n, a, b in stack[idx + 1:]:
                out.append(self.make(prompt, a, b, "Tag <%s> is never closed." % n, "Add </%s>." % n))
            del stack[idx:]
        for n, a, b in stack:
            out.append(self.make(prompt, a, b, "Tag <%s> is never closed." % n, "Add </%s>." % n))
        return out
