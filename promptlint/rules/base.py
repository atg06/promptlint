"""Rule base class."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ..models import Diagnostic, Fix, Prompt, Severity


class Rule:
    id = ""
    name = ""
    description = ""
    default_severity = Severity.WARNING
    rationale = ""
    bad = ""
    good = ""
    #: option name -> (default, documentation)
    options: Dict[str, Tuple[Any, str]] = {}

    def resolve_options(self, options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        merged = {k: v[0] for k, v in self.options.items()}
        if options:
            merged.update(options)
        return merged

    def check(self, prompt: Prompt, options: Optional[Dict[str, Any]] = None) -> List[Diagnostic]:
        raise NotImplementedError

    def make(self, prompt: Prompt, start: int, end: int, message: str,
             fix_hint: Optional[str] = None, fix: Optional[Fix] = None) -> Diagnostic:
        line, col = prompt.position(start)
        eline, ecol = prompt.position(max(end, start + 1) if end <= start else end)
        return Diagnostic(self.id, message, self.default_severity, line, col, eline, ecol, fix_hint, fix)
