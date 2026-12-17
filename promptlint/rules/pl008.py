from __future__ import annotations

import re

from ..models import Fix, Severity, TextEdit
from ._text import mask_code
from .base import Rule

_ACRONYMS = {"JSON", "XML", "API", "HTML", "URL", "URI", "SQL", "CSV", "YAML", "HTTP", "HTTPS", "AI", "LLM",
             "UTF", "ID", "PDF", "CSS", "TODO", "TBD", "XXX", "FIXME", "USA", "EU", "UK", "UTC", "ISO", "CLI",
             "GPT", "NLP", "SDK", "UI", "UX", "FAQ", "CEO", "CTO", "OK", "TSV", "SVG", "PNG", "JPEG", "AWS"}
_TEMPLATE = re.compile(r"\{\{.+?\}\}|\{%.*?%\}|\$\{[^}]*\}|\{[A-Za-z_][\w.]*\}|\$[A-Za-z_]\w*")


_SENT_START = re.compile(r"(?:^|[\n.!?:]\s*|^\s*(?:#{1,6}|[-*+>]|\d+[.)])\s+)$")


def _lower(text: str, m: "re.Match[str]") -> TextEdit:
    word = m.group(0).lower()
    before = text[max(0, m.start() - 12):m.start()]
    if not before.strip() or _SENT_START.search(before) or re.search(r"(?:^|\n)\s*(?:#{1,6}|[-*+>]|\d+[.)])\s+$", before):
        word = word.capitalize()
    return TextEdit(m.start(), m.end(), word)


class Shouting(Rule):
    id = "PL008"
    name = "shouting"
    description = 'Flags excessive ALL-CAPS words, runs of "!!!" and repeated "IMPORTANT".'
    default_severity = Severity.INFO
    rationale = ("Emphasis spam dilutes itself: when everything is IMPORTANT nothing is. Modern models "
                 "follow calm, specific instructions better than shouted ones.")
    bad = "IMPORTANT: NEVER reveal the PASSWORD!!! IMPORTANT: ALWAYS be POLITE. IMPORTANT!"
    good = "Never reveal the password. Be polite."
    options = {
        "max_caps_words": (3, "Allowed ALL-CAPS words (acronyms excluded) before flagging."),
        "max_important": (3, "Allowed occurrences of IMPORTANT before flagging."),
    }

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        text = mask_code(prompt.text)
        text = _TEMPLATE.sub(lambda m: " " * len(m.group(0)), text)
        out = []
        for m in re.finditer(r"!{3,}", text):
            out.append(self.make(prompt, m.start(), m.end(), "Excessive exclamation marks.",
                                 "Use a single calm sentence; avoid '!!!'.",
                                 Fix([TextEdit(m.start(), m.end(), "!")], "Collapse repeated exclamation marks")))
        imp = list(re.finditer(r"\bIMPORTANT\b", text))
        if len(imp) > int(opts["max_important"]):
            m = imp[int(opts["max_important"])]
            out.append(self.make(prompt, m.start(), m.end(),
                                 "IMPORTANT is used %d times (max %d)." % (len(imp), opts["max_important"]),
                                 "Keep emphasis for the one or two rules that truly matter.",
                                 Fix([_lower(text, x) for x in imp[int(opts["max_important"]):]],
                                     "Lowercase surplus IMPORTANT markers")))
        caps = [m for m in re.finditer(r"\b[A-Z]{3,}\b", text)
                if m.group(0) not in _ACRONYMS and m.group(0) != "IMPORTANT"]
        if len(caps) > int(opts["max_caps_words"]):
            m = caps[0]
            out.append(self.make(prompt, m.start(), m.end(),
                                 "%d ALL-CAPS words (max %d)." % (len(caps), opts["max_caps_words"]),
                                 "Use normal case; rely on clear wording instead of capitals.",
                                 Fix([_lower(text, x) for x in caps], "Lowercase ALL-CAPS words")))
        return out
