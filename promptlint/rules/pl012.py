from __future__ import annotations

import re

from ..models import Severity
from ._text import mask_code, sentences
from .base import Rule

_PRONOUN = re.compile(r"^(it|they|this|that)\b(?:['\u2019]s)?(?:\s+(\w+))?", re.I)
_AUX = {"is", "are", "was", "were", "should", "must", "will", "would", "can", "could", "may", "might", "has",
        "have", "had", "does", "do", "did", "needs", "means", "needs", "shall"}
_HEADING = re.compile(r"^\s*#{1,6}\s+\S")


class AmbiguousReference(Rule):
    id = "PL012"
    name = "ambiguous-reference"
    description = ('Flags a sentence that starts with "it", "this", "that" or "they" when nothing precedes '
                   "it in the prompt or section (the antecedent is unclear).")
    default_severity = Severity.INFO
    rationale = ("A pronoun at the very start of a prompt or right after a heading has nothing to point at, "
                 "so the model has to guess what \"it\" refers to.")
    bad = "It should be short and friendly."
    good = "The reply should be short and friendly."

    def check(self, prompt, options=None):
        text = mask_code(prompt.text)
        out = []
        seen_any = False
        for a, b in sentences(text):
            line_start = text.rfind("\n", 0, a) + 1
            line_end = text.find("\n", a)
            line = text[line_start:line_end if line_end != -1 else len(text)]
            if _HEADING.match(line):
                seen_any = True
                continue
            first = not seen_any
            seen_any = True
            opens_line = not text[line_start:a].strip(" \t#-*+>0123456789.)")
            if not first and not (opens_line and self._after_heading(text, line_start)):
                continue
            m = _PRONOUN.match(text[a:b])
            if not m:
                continue
            word, nxt = m.group(1).lower(), (m.group(2) or "").lower()
            if word in ("it", "they") or not nxt or nxt in _AUX:
                out.append(self.make(
                    prompt, a, a + len(m.group(1)),
                    'Sentence starts with "%s" but has no antecedent.' % m.group(1),
                    "Name the thing you are referring to instead of using a pronoun."))
        return out

    @staticmethod
    def _after_heading(text: str, line_start: int) -> bool:
        """True when the closest non-blank line above ``line_start`` is a Markdown heading."""
        end = line_start
        while end > 0:
            start = text.rfind("\n", 0, end - 1) + 1
            prev = text[start:end - 1] if text[end - 1:end] == "\n" else text[start:end]
            if prev.strip():
                return bool(_HEADING.match(prev))
            end = start
        return False
