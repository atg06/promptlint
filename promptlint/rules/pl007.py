from __future__ import annotations

import re
from typing import Dict

from ..models import Fix, Severity, TextEdit
from ._text import mask_code, removal_span, sentences
from .base import Rule


class DuplicateInstruction(Rule):
    id = "PL007"
    name = "duplicate-instruction"
    description = "Flags sentences that repeat an earlier sentence (after normalisation)."
    default_severity = Severity.WARNING
    rationale = "Repeated instructions waste tokens and drift apart when only one copy is edited later."
    bad = "Answer in French. ... Answer in French!"
    good = "State the instruction once, in the most prominent place."
    options = {"min_words": (4, "Sentences shorter than this many words are ignored.")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        text = mask_code(prompt.text)
        seen: Dict[str, int] = {}
        out = []
        for a, b in sentences(text):
            norm = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text[a:b].lower())).strip()
            if len(norm.split()) < int(opts["min_words"]):
                continue
            line = prompt.position(a)[0]
            if norm in seen:
                out.append(self.make(prompt, a, b, "Duplicate instruction (first seen on line %d)." % seen[norm],
                                     "Remove the repeated sentence.",
                                     Fix([TextEdit(*removal_span(prompt.text, a, b), "")],
                                         "Remove the duplicate sentence")))
            else:
                seen[norm] = line
        return out
