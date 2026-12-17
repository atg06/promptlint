from __future__ import annotations

import re

from ..models import Fix, Severity, TextEdit
from ._text import mask_code
from .base import Rule
from .lexicons import FILLER, LANGUAGES, phrase_regex, selected

_SENT_START = re.compile(r"(?:^|[.!?:]\s+|\n\s*(?:#{1,6}\s+|[-*+>]\s+|\d+[.)]\s+)?)$")


class PolitenessFiller(Rule):
    id = "PL019"
    name = "politeness-filler"
    description = ('Flags filler such as "please kindly", "if you could" and "I would like you to" '
                   "(also Turkish, German, Spanish, French). Safe English cases are auto-fixable.")
    default_severity = Severity.INFO
    rationale = ("Hedges and ceremony cost tokens on every call and soften the instruction. A direct "
                 "imperative is clearer to the model and cheaper.")
    bad = "I would like you to please kindly summarize the text."
    good = "Summarize the text."
    options = {"languages": (list(LANGUAGES), "Language codes to check (en, tr, de, es, fr).")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        entries = selected(FILLER, opts["languages"])
        safe = {re.sub(r"\s+", " ", p.lower().replace("\u2019", "'")) for p, ok in entries if ok}
        pattern = phrase_regex([p for p, _ in entries])
        if pattern is None:
            return []
        text = mask_code(prompt.text)
        full = prompt.text
        out = []
        for m in pattern.finditer(text):
            shown = re.sub(r"\s+", " ", m.group(0))
            fix = None
            if shown.lower().replace("\u2019", "'") in safe:
                fix = self._fix(full, text, m.start(), m.end())
            out.append(self.make(
                prompt, m.start(), m.end(), 'Politeness filler "%s" wastes tokens.' % shown,
                "State the instruction directly (e.g. \"Summarize ...\").", fix))
        return out

    @staticmethod
    def _fix(full, text, a, b):
        e = b
        while e < len(full) and full[e] in " \t":
            e += 1
        if e == b or e >= len(full) or not (full[e].isalnum() or full[e] in "\"'("):
            return None
        nxt = full[e]
        at_start = bool(_SENT_START.search(full[max(0, a - 16):a])) or a == 0
        if at_start and nxt.islower():
            return Fix([TextEdit(a, e + 1, nxt.upper())], "Remove politeness filler")
        return Fix([TextEdit(a, e, "")], "Remove politeness filler")
