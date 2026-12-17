from __future__ import annotations

import re
from typing import List, Tuple

from ..models import Severity
from ._text import mask_code
from .base import Rule

_ART = r"(?:a|an|the)"
_PATTERNS = [
    re.compile(r"\byou\s+are\s+(?:now\s+)?" + _ART + r"\s+(?P<p>[^\n.,;:!?()]+)", re.I),
    re.compile(r"\byou(?:'re|\u2019re)\s+(?:now\s+)?" + _ART + r"\s+(?P<p>[^\n.,;:!?()]+)", re.I),
    re.compile(r"\b(?:act|behave|respond)\s+as\s+(?:if\s+you\s+(?:were|are)\s+)?" + _ART + r"\s+(?P<p>[^\n.,;:!?()]+)", re.I),
    re.compile(r"\byour\s+role\s+is\s+(?:to\s+be\s+)?" + _ART + r"\s+(?P<p>[^\n.,;:!?()]+)", re.I),
    re.compile(r"\b(?:du\s+bist|sie\s+sind)\s+(?:ein|eine|der|die)\s+(?P<p>[^\n.,;:!?()]+)", re.I),
    re.compile(r"\b(?:eres|actúa\s+como|actua\s+como)\s+(?:un|una|el|la)\s+(?P<p>[^\n.,;:!?()]+)", re.I),
    re.compile(r"\b(?:tu\s+es|vous\s+êtes|agis\s+comme|agissez\s+comme)\s+(?:un|une|le|la)\s+(?P<p>[^\n.,;:!?()]+)", re.I),
    re.compile(r"\bsen\s+bir\s+(?P<p>[^\n.,;:!?()]+?)(?:sin|sın|sun|sün)\b", re.I),
]
_STOP = {"who", "that", "which", "whose", "and", "with", "for", "in", "of", "to", "at", "on", "specializing",
         "specialized", "specialising", "trained", "working", "helping", "whom", "when", "where", "while", "but",
         "qui", "que", "und", "der", "die", "das", "y", "que", "de", "para", "pour", "et", "für"}
_GENERIC = {"assistant", "helpful assistant", "ai assistant", "ai", "language model", "large language model",
            "model", "chatbot", "helpful ai assistant", "helpful ai", "assistente", "asistente", "assistent"}


def _persona(raw: str) -> str:
    words: List[str] = []
    for w in re.findall(r"[\w'\u2019-]+", raw.lower()):
        if w in _STOP and words:
            break
        words.append(w)
        if len(words) >= 6:
            break
    return " ".join(words)


def _same(a: str, b: str) -> bool:
    if a == b or a in b or b in a:
        return True
    sa, sb = set(a.split()), set(b.split())
    return bool(sa and sb and (sa <= sb or sb <= sa))


class RoleConfusion(Rule):
    id = "PL014"
    name = "role-confusion"
    description = 'Flags prompts that assign several different personas ("You are a X" ... "You are a Y").'
    default_severity = Severity.WARNING
    rationale = ("Two different role statements pull the model in opposite directions; it may switch persona "
                 "mid-answer or blend them. Give one clear role per prompt.")
    bad = "You are a strict lawyer.\nYou are a friendly kindergarten teacher."
    good = "You are a lawyer who explains legal terms in a friendly, simple way."

    def check(self, prompt, options=None):
        text = mask_code(prompt.text)
        found: List[Tuple[int, int, str]] = []
        for pat in _PATTERNS:
            for m in pat.finditer(text):
                p = _persona(m.group("p"))
                if p:
                    found.append((m.start(), m.end(), p))
        found.sort()
        # drop overlapping matches of different patterns on the same span
        cleaned: List[Tuple[int, int, str]] = []
        for item in found:
            if cleaned and item[0] < cleaned[-1][1]:
                continue
            cleaned.append(item)
        out = []
        kept: List[str] = []
        for start, end, p in cleaned:
            if p in _GENERIC:
                continue
            if kept and not any(_same(p, k) for k in kept):
                out.append(self.make(
                    prompt, start, end,
                    'Conflicting persona "%s" (earlier: "%s").' % (p, kept[0]),
                    "Keep a single role statement or merge the personas into one."))
            kept.append(p)
        return out
