from __future__ import annotations

import re

from ..models import Severity
from .base import Rule

_PATTERNS = [
    ("OpenAI/Anthropic-style API key", re.compile(r"(?<![\w-])sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"(?<![\w])(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("AWS access key id", re.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Z0-9])")),
    ("Slack token", re.compile(r"(?<![\w])xox[abposr]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"(?<![\w-])AIza[0-9A-Za-z_-]{35}")),
    ("private key block", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("hard-coded credential", re.compile(
        r"(?i)\b(?:api[_-]?key|secret|access[_-]?token|auth[_-]?token|password|passwd)\b\s*[:=]\s*[\"']"
        r"(?P<v>(?=[^\"'\s]*[A-Za-z])(?=[^\"'\s]*\d)[^\"'\s{}$<>]{16,})[\"']")),
]
_PLACEHOLDER = re.compile(r"^[xX*.\-_]+$")


def _redact(raw: str) -> str:
    return raw[:4] + "..." if len(raw) > 8 else "..."


class SecretInPrompt(Rule):
    id = "PL016"
    name = "secret-in-prompt"
    description = ("Flags hard-coded API keys and tokens (sk-, ghp_, AKIA, xox, private key blocks). "
                   "Scans code blocks too.")
    default_severity = Severity.ERROR
    rationale = ("Anything in a prompt is sent to a third party and often logged or stored. A key pasted "
                 "into a prompt file is also committed to version control. Load secrets from the "
                 "environment instead.")
    bad = "Call the API with the key sk-<40 random characters>."
    good = "Call the API with the key in {{api_key}} (loaded from the environment at run time)."

    def check(self, prompt, options=None):
        text = prompt.text
        out = []
        taken = []
        for label, pat in _PATTERNS:
            for m in pat.finditer(text):
                if any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                body = m.group("v") if "v" in pat.groupindex else re.sub(r"^[A-Za-z_]+-", "", m.group(0))
                if _PLACEHOLDER.match(body.strip("-_")) or not body.strip("-_"):
                    continue
                taken.append((m.start(), m.end()))
                out.append(self.make(
                    prompt, m.start(), m.end(),
                    "Possible %s in prompt (%s); never hard-code secrets." % (label, _redact(m.group(0))),
                    "Remove it, rotate the key, and inject it from the environment."))
        out.sort(key=lambda d: (d.line, d.column))
        return out
