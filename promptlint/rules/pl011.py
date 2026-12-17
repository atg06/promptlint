from __future__ import annotations

import re

from ..models import Severity
from ._text import mask_code
from .base import Rule
from .lexicons import DATE_VARIABLE_HINT, LANGUAGES, RELATIVE_TIME, phrase_regex, selected

_VAR = re.compile(r"\{\{\s*([^}]+?)\s*\}\}|\$\{([^}]+)\}|(?<![{$\w])\{([A-Za-z_][\w.]*)\}(?!\})|(?<![\w$])\$([A-Za-z_]\w*)")
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_DATE_LABEL = re.compile(r"\b(?:date|datum|fecha|tarih)\s*[:=]", re.I)


def _has_date_source(text: str) -> bool:
    if _ISO_DATE.search(text) or _DATE_LABEL.search(text):
        return True
    for m in _VAR.finditer(text):
        name = next(g for g in m.groups() if g)
        if DATE_VARIABLE_HINT.search(name):
            return True
    return False


class RelativeTime(Rule):
    id = "PL011"
    name = "relative-time"
    description = ('Flags relative time words ("today", "currently", "latest", "this year", "recently") '
                   "when the prompt provides no date. Also detects Turkish, German, Spanish and French.")
    default_severity = Severity.INFO
    rationale = ("A model has no clock: \"today\" and \"latest\" resolve to its training cut-off, not to the "
                 "moment of the call. Inject the real date (e.g. {{current_date}}) or name the exact period.")
    bad = "Summarize the latest news about the company today."
    good = "Today's date is {{current_date}}. Summarize news about the company published after 2025-01-01."
    options = {"languages": (list(LANGUAGES), "Language codes to check (en, tr, de, es, fr).")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        pattern = phrase_regex(selected(RELATIVE_TIME, opts["languages"]))
        if pattern is None:
            return []
        text = mask_code(prompt.text)
        if _has_date_source(text):
            return []
        out = []
        for m in pattern.finditer(text):
            out.append(self.make(
                prompt, m.start(), m.end(),
                'Relative time "%s" without a provided date.' % re.sub(r"\s+", " ", m.group(0)),
                "Pass the current date as a variable or state an explicit date or range."))
        return out
