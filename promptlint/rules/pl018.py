from __future__ import annotations

import re
from typing import Dict, List, Tuple

from ..models import Severity
from ._text import mask_code
from .base import Rule

_SYNTAXES = [
    ("{{x}}", re.compile(r"\{\{\s*([A-Za-z_][\w]*)(?:\.[\w.]+)?\s*(?:\|[^}]*)?\}\}")),
    ("${x}", re.compile(r"\$\{\s*([A-Za-z_]\w*)[^}]*\}")),
    ("{x}", re.compile(r"(?<![{$\w])\{\s*([A-Za-z_]\w*)\s*\}(?!\})")),
    ("$x", re.compile(r"(?<![\w$])\$([A-Za-z_]\w*)")),
]


def _norm(name: str) -> str:
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    return snake.lower().replace("_", "")


def _typo(a: str, b: str) -> bool:
    """Exactly one inserted/deleted/substituted letter (not a digit or plural 's')."""
    if a == b or abs(len(a) - len(b)) > 1 or min(len(a), len(b)) < 6:
        return False
    if len(a) == len(b):
        diff = [(x, y) for x, y in zip(a, b) if x != y]
        return len(diff) == 1 and not (diff[0][0].isdigit() or diff[0][1].isdigit())
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    for i in range(len(long_)):
        if long_[:i] + long_[i + 1:] == short:
            return long_[i] not in "s" + "0123456789" or i != len(long_) - 1 and not long_[i].isdigit()
    return False


class TemplateVarMismatch(Rule):
    id = "PL018"
    name = "template-var-mismatch"
    description = ("Flags the same template variable written in mixed syntaxes ({x} and {{x}}) and "
                   "near-duplicate variable names (user_name vs username).")
    default_severity = Severity.WARNING
    rationale = ("Template engines only substitute their own syntax, so a variable written two ways is "
                 "silently left as raw text in one of them. Near-duplicate names are usually typos.")
    bad = "Hello {{user_name}}, your id is {username}."
    good = "Hello {{user_name}}, your id is {{user_id}}."

    def check(self, prompt, options=None):
        text = mask_code(prompt.text)
        occ: List[Tuple[int, int, str, str]] = []  # start, end, syntax, name
        taken: List[Tuple[int, int]] = []
        for syntax, pat in _SYNTAXES:
            for m in pat.finditer(text):
                if any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                taken.append((m.start(), m.end()))
                occ.append((m.start(), m.end(), syntax, m.group(1)))
        occ.sort()
        out = []
        by_name: Dict[str, Tuple[str, int]] = {}
        reported = set()
        for start, end, syntax, name in occ:
            if name in by_name and by_name[name][0] != syntax and (name, syntax) not in reported:
                reported.add((name, syntax))
                out.append(self.make(
                    prompt, start, end,
                    'Variable "%s" is written as %s here but as %s elsewhere.' % (name, syntax, by_name[name][0]),
                    "Use one template syntax for every variable."))
            by_name.setdefault(name, (syntax, start))
        names: Dict[str, Tuple[str, int, int]] = {}
        done = set()
        for start, end, syntax, name in occ:
            if name in names:
                continue
            for other, (_, ostart, _) in list(names.items()):
                if (_norm(other) == _norm(name) or _typo(_norm(other), _norm(name))) and (other, name) not in done:
                    done.add((other, name))
                    out.append(self.make(
                        prompt, start, end,
                        'Variable "%s" looks like a near-duplicate of "%s".' % (name, other),
                        "Use one spelling for the variable."))
                    break
            names[name] = (syntax, start, end)
        out.sort(key=lambda d: (d.line, d.column))
        return out
