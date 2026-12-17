from __future__ import annotations

import re

from ..models import Severity
from ._text import mask_code
from .base import Rule

I = re.I
_PAIRS = [
    ("length (concise vs detailed)",
     re.compile(r"\b(?:be|stay|remain|keep\s+(?:it|things|answers?|responses?|replies|your\s+\w+))\s+"
                r"(?:very\s+|extremely\s+|as\s+)?(?:concise|brief|short|terse)\b"
                r"|\b(?:answer|respond|reply|explain|write|summari[sz]e)\s+(?:concisely|briefly|tersely)\b", I),
     re.compile(r"\b(?:be|remain|keep\s+(?:it|things))\s+(?:very\s+|extremely\s+)?"
                r"(?:detailed|thorough|comprehensive|exhaustive|verbose)\b"
                r"|\b(?:answer|respond|reply|explain|write)\s+(?:in\s+detail|in\s+depth|thoroughly|"
                r"comprehensively|exhaustively)\b"
                r"|\b(?:provide|give|include)\s+(?:an?\s+)?(?:detailed|thorough|comprehensive|in-depth)\b[^.\n]{0,30}?"
                r"\b(?:explanations?|answers?|responses?|analysis|details)\b", I)),
    ("lists (bullets vs no lists)",
     re.compile(r"\b(?:use|write|format\s+(?:it\s+)?(?:as|with)|respond\s+with|answer\s+with|reply\s+with|"
                r"output|return|provide)\s+(?:a\s+|the\s+)?(?:bullet(?:ed)?[- ](?:points?|lists?)|bullets|"
                r"numbered\s+lists?|lists?)\b", I),
     re.compile(r"\b(?:no|avoid|without|never\s+use|do\s+not\s+use|don'?t\s+use)\s+(?:any\s+)?"
                r"(?:bullet(?:ed)?[- ]?(?:points?|lists?)|bullets|numbered\s+lists?|lists?)\b", I)),
    ("format (JSON vs plain text)",
     re.compile(r"\b(?:respond|reply|answer|output|return|write)\s+(?:only\s+|strictly\s+)?(?:in|with|as|using)\s+"
                r"(?:valid\s+)?json\b|\bjson\s+only\b", I),
     re.compile(r"\b(?:respond|reply|answer|output|write|return)\s+(?:only\s+)?(?:in|as|with)\s+plain[- ]?text\b"
                r"|\bno\s+json\b|\bnot\s+(?:in\s+)?json\b|\bwithout\s+json\b"
                r"|\bdo\s+not\s+(?:use|output|return)\s+json\b", I)),
]


class ConflictingInstructions(Rule):
    id = "PL002"
    name = "conflicting-instructions"
    description = "Flags contradictory instructions about length, list formatting or output format."
    default_severity = Severity.ERROR
    rationale = ("When a prompt asks for opposite things the model silently picks one, and which one it "
                 "picks can change from run to run. Contradictions are bugs, not style issues.")
    bad = "Be concise. Provide a detailed, thorough explanation."
    good = "Answer in at most 3 sentences, then list the details in a collapsible appendix."

    def check(self, prompt, options=None):
        text = mask_code(prompt.text)
        out = []
        for label, pa, pb in _PAIRS:
            ma = list(pa.finditer(text))
            mb = list(pb.finditer(text))
            ma = [m for m in ma if not any(m.start() < b.end() and b.start() < m.end() for b in mb)]
            mb = [m for m in mb if not any(m.start() < a.end() and a.start() < m.end() for a in ma)]
            if not ma or not mb:
                continue
            a, b = ma[0], mb[0]
            first, second = (a, b) if a.start() <= b.start() else (b, a)
            l1 = prompt.position(first.start())[0]
            out.append(self.make(
                prompt, second.start(), second.end(),
                'Conflicting %s: "%s" contradicts "%s" (line %d).' % (
                    label, re.sub(r"\s+", " ", second.group(0)), re.sub(r"\s+", " ", first.group(0)), l1),
                "Keep only one of the two instructions or state when each applies."))
        return out
