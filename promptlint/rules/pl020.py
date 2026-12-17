from __future__ import annotations

import re
from typing import List, Tuple

from ..models import Severity
from ._text import mask_code, scan_fences, sentences
from .base import Rule

_TAG = re.compile(r"<([A-Za-z][\w:.-]*)(?:\s[^>]*)?>(.*?)</\1\s*>", re.S)
_INSTR_TAGS = {"instructions", "instruction", "task", "rules", "rule", "role", "system", "prompt", "guidelines",
               "constraints", "requirements", "format", "output_format", "question", "query", "request"}
_TRIPLE = re.compile(r"(\"\"\"|''')(.*?)\1", re.S)
_VAR_LINE = re.compile(r"^[ \t]*(?:\{\{[^}\n]+\}\}|\$\{[^}\n]+\}|\{[A-Za-z_][\w.]*\})[ \t]*$", re.M)
_INSTR = re.compile(
    r"^(?:please\s+)?(?:summari[sz]e|translate|answer|classify|extract|write|list|explain|analy[sz]e|rewrite|"
    r"generate|create|describe|identify|determine|compare|review|evaluate|reply|respond|return|output|"
    r"give|provide|find|tell|convert|fix|check|rate|score|label|tag|categori[sz]e|paraphrase|edit|"
    r"proofread|decide|predict|compute|calculate|select|choose|pick|use|follow|read|based on)\b"
    r"|\byou\s+(?:are|must|should|will|need\s+to|have\s+to)\b|\byour\s+(?:task|job|goal)\b|"
    r"\b(?:task|instructions?)\s*:|\bwhat\s+(?:is|are)\b|\?\s*$", re.I)


def _merge(spans: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


class InstructionAfterData(Rule):
    id = "PL020"
    name = "instruction-after-data"
    description = ("Flags prompts whose only instruction comes after a large data or variable block "
                   "(more than 60% of the prompt).")
    default_severity = Severity.INFO
    rationale = ("With long inputs models follow the question best when the data comes first only if the "
                 "task is also stated up front. An instruction that appears only after a huge document is "
                 "easy to lose and makes the model read the data without a purpose.")
    bad = "<document>\n{{document}}\n</document>\nSummarize it in three bullet points."
    good = "Summarize the document in three bullet points.\n<document>\n{{document}}\n</document>"
    options = {
        "data_ratio": (0.6, "Minimum share of the prompt that must be data before the rule applies."),
        "variable_weight": (2000, "Assumed size in characters of a variable that stands alone on a line."),
    }

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        text = prompt.text
        if not text.strip():
            return []
        spans: List[Tuple[int, int]] = list(scan_fences(text)[0])
        spans += [m.span() for m in _TRIPLE.finditer(text)]
        for m in _TAG.finditer(text):
            if m.group(1).lower() not in _INSTR_TAGS:
                spans.append(m.span())
        var_spans = [m.span() for m in _VAR_LINE.finditer(text)]
        data = _merge(spans)
        if not data and not var_spans:
            return []
        weight = int(opts["variable_weight"])
        regions = _merge(data + var_spans)
        real = sum(b - a for a, b in regions)
        virtual = sum(max(0, weight - (b - a)) for a, b in var_spans)
        total = len(text) + virtual
        if (real + virtual) / float(total) <= float(opts["data_ratio"]):
            return []
        first = regions[0][0]
        masked = mask_code(text)
        instr = []
        for a, b in sentences(masked):
            if any(x <= a < y for x, y in regions):
                continue
            if _INSTR.search(text[a:b]):
                instr.append((a, b))
        if not instr or any(b <= first for a, b in instr):
            return []
        a, b = instr[0]
        return [self.make(prompt, a, b, "The instruction only appears after a large data block.",
                          "Move the task description before the data and repeat the key question after it.")]
