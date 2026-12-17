"""Inline disable comments (OZ-012).

Supported inside ``#``, ``<!-- -->`` or ``{# #}`` comments::

    promptlint-disable-next-line PL001, PL005
    promptlint-disable PL006          (from this line on, until promptlint-enable)
    promptlint-enable PL006

A ``promptlint-disable`` placed before any real content (only blank or directive
lines above it) covers the whole file, including file-level diagnostics.
"""
from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple

from .models import Prompt

_DIRECTIVE = re.compile(r"(?:<!--|\{#|#)\s*promptlint-(disable-next-line|disable|enable)\b([^\n]*)")
_ALL = "*"
_INF = 10 ** 9


def _parse_rules(tail: str) -> Set[str]:
    tail = tail.split("-->")[0].split("#}")[0]
    tail = re.split(r"\s--\s", tail)[0]
    from .rules import get_rule  # local import avoids cycles

    found: Set[str] = set()
    for tok in re.findall(r"[A-Za-z][\w-]*", tail):
        if tok.lower() == "all":
            found.add(_ALL)
            continue
        rule = get_rule(tok)
        if rule is not None:
            found.add(rule.id)
    return found or {_ALL}


class Directives:
    def __init__(self, prompt: Prompt) -> None:
        self.next_line: Dict[int, Set[str]] = {}
        self.ranges: List[Tuple[str, int, int]] = []
        open_ranges: Dict[str, int] = {}
        only_leading = True
        for i, line in enumerate(prompt.lines, start=1):
            m = _DIRECTIVE.search(line)
            if not m:
                if line.strip():
                    only_leading = False
                continue
            kind, tail = m.group(1), m.group(2)
            rules = _parse_rules(tail)
            if kind == "disable-next-line":
                self.next_line.setdefault(i + 1, set()).update(rules)
                if line[: m.start()].strip():
                    only_leading = False
            elif kind == "disable":
                start = 1 if only_leading and not line[: m.start()].strip() else i
                for r in rules:
                    open_ranges.setdefault(r, start)
            else:  # enable
                for r in rules:
                    if r == _ALL:
                        for k in list(open_ranges):
                            self.ranges.append((k, open_ranges.pop(k), i))
                    elif r in open_ranges:
                        self.ranges.append((r, open_ranges.pop(r), i))
        for r, start in open_ranges.items():
            self.ranges.append((r, start, _INF))

    def is_disabled(self, rule_id: str, line: int) -> bool:
        s = self.next_line.get(line)
        if s and (rule_id in s or _ALL in s):
            return True
        for r, a, b in self.ranges:
            if (r == rule_id or r == _ALL) and a <= line <= b:
                return True
        return False
