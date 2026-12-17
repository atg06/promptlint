from __future__ import annotations

import re

from ..models import Severity
from ._text import mask_code
from .lexicons import LANGUAGES, VAGUE, selected
from .base import Rule

DEFAULT_WORDS = ["some", "a few", "several", "etc.", "and so on", "and so forth", "as needed", "as necessary"]


class VagueQuantifier(Rule):
    id = "PL001"
    name = "vague-quantifier"
    description = 'Flags vague quantities such as "some", "a few", "several", "etc." and "as needed".'
    default_severity = Severity.WARNING
    rationale = ("Models interpret vague quantities inconsistently between runs and between model "
                 "versions. Exact numbers or explicit criteria make output reproducible.")
    bad = "Give some examples of each category, a few bullet points, and so on."
    good = "Give 3 examples of each category and exactly 4 bullet points."
    options = {
        "words": (DEFAULT_WORDS, "List of vague phrases to flag (replaces the default list)."),
        "extra_words": ([], "Additional phrases to flag on top of `words`."),
        "languages": (list(LANGUAGES), "Language codes whose vague phrases are added when `words` is the "
                                       "default list (en, tr, de, es, fr)."),
    }

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        words = list(opts["words"]) + list(opts["extra_words"])
        if list(opts["words"]) == DEFAULT_WORDS:
            words += [w for w in selected(VAGUE, opts["languages"]) if w not in words]
        if not words:
            return []
        parts = []
        for w in sorted(words, key=len, reverse=True):
            w = w.strip()
            dot = w.endswith(".")
            core = re.escape(w.rstrip(".")).replace(r"\ ", r"\s+")
            parts.append(core + (r"\.?" if dot else ""))
        pattern = re.compile(r"(?<![\w])(?:" + "|".join(parts) + r")(?![\w])", re.I)
        text = mask_code(prompt.text)
        out = []
        for m in pattern.finditer(text):
            shown = m.group(0)
            out.append(self.make(
                prompt, m.start(), m.end(),
                'Vague quantifier "%s"; give an exact number or criterion.' % re.sub(r"\s+", " ", shown),
                "Replace with a concrete count, range or selection rule."))
        return out
