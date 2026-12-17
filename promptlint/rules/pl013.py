from __future__ import annotations

import re

from ..models import Severity
from ._text import mask_code, sentences
from .base import Rule

_WORD = re.compile(r"[^\W_][\w'\u2019-]*")


class LongSentence(Rule):
    id = "PL013"
    name = "long-sentence"
    description = "Flags sentences longer than 40 words (option `max_words`)."
    default_severity = Severity.INFO
    rationale = ("Very long sentences bury constraints in subordinate clauses where they are easy to miss. "
                 "Split them into short sentences or a list.")
    bad = "Write a summary that covers the history, the main people, the key events, the economic impact, " \
          "the cultural impact, the criticism it received and the lessons learned, while keeping the tone " \
          "neutral and avoiding any speculation about what might happen next in the future."
    good = "Write a summary with these parts:\n- history\n- key events\n- impact\nKeep the tone neutral."
    options = {"max_words": (40, "Sentences with more words than this are flagged.")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        limit = int(opts["max_words"])
        text = mask_code(prompt.text)
        out = []
        for a, b in sentences(text):
            n = len(_WORD.findall(text[a:b]))
            if n > limit:
                out.append(self.make(prompt, a, b, "Sentence has %d words (max %d)." % (n, limit),
                                     "Split it into shorter sentences or a list."))
        return out
