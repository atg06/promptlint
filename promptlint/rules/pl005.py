from __future__ import annotations

import re

from ..models import Severity
from ._text import mask_code, sentences
from .base import Rule
from .lexicons import LANGUAGES, NEGATION, POSITIVE, phrase_regex, selected

_NEG = re.compile(r"\b(?:don'?t|do\s+not|never|must\s+not|mustn'?t|should\s+not|shouldn'?t|cannot|can'?t)\b", re.I)
_POS = re.compile(r"\b(?:instead|rather|but|however|otherwise|always|only|except|unless|prefer|ensure|"
                  r"make\s+sure|stick\s+to)\b|;|\u2014", re.I)
_NEXT_POS = re.compile(r"^\W*(?:instead|rather|always|only)\b", re.I)


class NegativeOnlyInstruction(Rule):
    id = "PL005"
    name = "negative-only-instruction"
    description = 'Flags "don\'t / never / do not" instructions that give no positive alternative.'
    default_severity = Severity.INFO
    rationale = ("Telling a model what not to do leaves the desired behaviour unspecified and can even "
                 "prime the forbidden behaviour. Pair every prohibition with what to do instead.")
    bad = "Don't be verbose."
    good = "Keep answers under 80 words."
    options = {"languages": (list(LANGUAGES), "Language codes whose negations/alternatives are recognised "
                                              "(en, tr, de, es, fr).")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        neg_re, pos_re = _NEG, _POS
        extra_neg = phrase_regex(selected(NEGATION, opts["languages"]))
        extra_pos = phrase_regex(selected(POSITIVE, opts["languages"]))
        if extra_neg is not None:
            neg_re = re.compile(_NEG.pattern + "|" + extra_neg.pattern, re.I)
        if extra_pos is not None:
            pos_re = re.compile(_POS.pattern + "|" + extra_pos.pattern, re.I)
        text = mask_code(prompt.text)
        spans = sentences(text)
        out = []
        for i, (a, b) in enumerate(spans):
            s = text[a:b]
            m = neg_re.search(s)
            if not m:
                continue
            rest = s[:m.start()] + " " + s[m.end():]
            if pos_re.search(rest):
                continue
            nxt = text[spans[i + 1][0]:spans[i + 1][1]] if i + 1 < len(spans) else ""
            if nxt and (_NEXT_POS.match(nxt) or (extra_pos is not None
                                                 and extra_pos.match(nxt, len(nxt) - len(nxt.lstrip(" \t\"'(*_-"))))):
                continue
            out.append(self.make(
                prompt, a + m.start(), a + m.end(),
                'Negative-only instruction ("%s"): say what to do instead.' % s.strip()[:60],
                "Rewrite as a positive instruction describing the desired behaviour."))
        return out
