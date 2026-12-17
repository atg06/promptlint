from __future__ import annotations

import re

from ..models import Severity
from .base import Rule

_FORMAT = re.compile(
    r"\b(?:json|yaml|xml|csv|markdown|html|bullet(?:ed)?|lists?|tables?|schema|format(?:ted|ting)?|"
    r"returns?|respond\s+with|reply\s+with|answer\s+with|respond\s+in|reply\s+in|answer\s+in|"
    r"output\s+(?:format|as|in|only)|step[- ]by[- ]step|sentences?|paragraphs?)\b", re.I)


class MissingOutputFormat(Rule):
    id = "PL003"
    name = "missing-output-format"
    description = "Flags longer prompts that never say what shape the answer should have."
    default_severity = Severity.INFO
    rationale = ("Without an explicit output format, answers vary in structure, which breaks parsers "
                 "and makes evaluation hard.")
    bad = "You are a support agent. Read the customer email below and help the customer with their problem, " \
          "keeping the tone of the company in mind and thinking about what the customer needs most right now."
    good = "...same instructions... Respond with a JSON object: {\"reply\": string, \"priority\": \"low\"|\"high\"}."
    options = {"min_words": (40, "Prompts shorter than this many words are not checked.")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        text = prompt.text
        words = re.findall(r"\S+", text)
        if len(words) < int(opts["min_words"]) or _FORMAT.search(text):
            return []
        m = re.search(r"\S", text)
        start = m.start()
        end = text.find("\n", start)
        end = len(text) if end == -1 else end
        return [self.make(prompt, start, end,
                          "Prompt has %d words but does not specify an output format." % len(words),
                          "Add a line such as 'Respond with a JSON object ...' or 'Return a markdown list'.")]
