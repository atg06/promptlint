from __future__ import annotations

import re
from typing import List, Tuple

from ..models import Severity
from ._text import mask_code
from .base import Rule

_LABEL = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?(?:\*\*)?(Input|Output|Question|Answer|Q|A)(?:[ \t]*\d+)?(?:\*\*)?[ \t]*:",
                    re.I | re.M)
_FAMILY = {"input": ("io", 0), "output": ("io", 1), "q": ("qa", 0), "question": ("qa", 0),
           "a": ("qa", 1), "answer": ("qa", 1)}
_EXAMPLE = re.compile(r"<(example|shot|demo)\b[^>]*>(.*?)</\1\s*>", re.I | re.S)
_CHILD = re.compile(r"<([A-Za-z][\w:-]*)\b[^>]*>")


class InconsistentExamples(Rule):
    id = "PL015"
    name = "inconsistent-examples"
    description = ("Flags few-shot examples (Input:/Output:, Q:/A:, <example> blocks) whose structure or "
                   "label counts do not match.")
    default_severity = Severity.WARNING
    rationale = ("Few-shot examples teach the format by pattern. A missing label, a different label style or "
                 "a differently shaped example teaches the model that the format is optional.")
    bad = "Input: cat\nOutput: animal\nInput: rose\nInput: car\nOutput: vehicle"
    good = "Input: cat\nOutput: animal\nInput: rose\nOutput: plant"

    def check(self, prompt, options=None):
        text = mask_code(prompt.text)
        out = []
        out += self._labels(prompt, text)
        out += self._blocks(prompt, text)
        return out

    def _labels(self, prompt, text) -> list:
        labels: List[Tuple[int, int, str, int]] = []  # start, end, family, index
        for m in _LABEL.finditer(text):
            fam, idx = _FAMILY[m.group(1).lower()]
            labels.append((m.start(1), m.end(1), fam, idx))
        out = []
        fams = sorted({f for _, _, f, _ in labels})
        if len(fams) > 1:
            second = [l for l in labels if l[2] == fams[1]][0]
            out.append(self.make(prompt, second[0], second[1],
                                 "Examples mix label styles (Input/Output and Question/Answer).",
                                 "Use the same labels in every example."))
        for fam in fams:
            seq = [l for l in labels if l[2] == fam]
            if len(seq) < 2:
                continue
            ins = sum(1 for l in seq if l[3] == 0)
            outs = len(seq) - ins
            flagged = False
            for prev, cur in zip(seq, seq[1:]):
                if prev[3] == cur[3]:
                    out.append(self.make(prompt, cur[0], cur[1],
                                         "Example labels out of sequence: two consecutive %s labels." %
                                         ("input" if cur[3] == 0 else "output"),
                                         "Give every example exactly one input and one output."))
                    flagged = True
                    break
            if not flagged and ins != outs and not (ins == outs + 1 and seq[-1][3] == 0):
                last = seq[-1]
                out.append(self.make(prompt, last[0], last[1],
                                     "%d input label(s) but %d output label(s) in the examples." % (ins, outs),
                                     "Give every example exactly one input and one output."))
        return out

    def _blocks(self, prompt, text) -> list:
        blocks = list(_EXAMPLE.finditer(text))
        if len(blocks) < 2:
            return []
        sigs = [tuple(c.lower() for c in _CHILD.findall(b.group(2))) for b in blocks]
        base = sigs[0]
        out = []
        for b, sig in zip(blocks[1:], sigs[1:]):
            if sig != base:
                out.append(self.make(prompt, b.start(), b.start() + len(b.group(0).split(">", 1)[0]) + 1,
                                     "<example> block has a different structure (%s) than the first (%s)." % (
                                         ", ".join(sig) or "plain text", ", ".join(base) or "plain text"),
                                     "Use the same child tags in every example."))
                break
        return out
