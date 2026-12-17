from __future__ import annotations

import re

from ..models import Severity
from ._text import mask_code
from .base import Rule

_PATTERNS = [
    re.compile(r"\b(?:TODO|TBD|XXX|FIXME)\b"),
    re.compile(r"\[\s*INSERT\b[^\]\n]*\]", re.I),
    re.compile(r"<\s*(?:placeholder|insert|your|enter|fill[ _-]?in)\b[^<>\n]*>", re.I),
]


class UndefinedPlaceholder(Rule):
    id = "PL010"
    name = "undefined-placeholder"
    description = "Flags leftover TODO/TBD/XXX/FIXME markers, [INSERT ...] and <placeholder> text."
    default_severity = Severity.ERROR
    rationale = "Unfilled placeholders ship to the model verbatim and produce confused or leaky output."
    bad = "Write a reply to [INSERT customer name] about TODO."
    good = "Write a reply to {{customer_name}} about {{topic}}."
    options = {"extra_patterns": ([], "Additional regular expressions that mark a placeholder.")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        pats = list(_PATTERNS) + [re.compile(p) for p in opts["extra_patterns"]]
        text = mask_code(prompt.text)
        found = {}
        for p in pats:
            for m in p.finditer(text):
                found.setdefault((m.start(), m.end()), m.group(0))
        return [self.make(prompt, a, b, 'Unresolved placeholder "%s".' % s.strip(),
                          "Fill it in or turn it into a template variable.")
                for (a, b), s in sorted(found.items())]
