"""Built-in config presets for ``extends`` (OZ-034).

* ``promptlint:all``          every rule on, at its default severity (the behaviour without a config);
* ``promptlint:recommended``  like ``all`` but the purely stylistic info rules are off
                              (PL008 shouting, PL013 long sentence, PL019 politeness filler);
* ``promptlint:strict``       every rule on, each severity raised one level (info -> warning,
                              warning -> error; errors stay errors).
"""
from __future__ import annotations

from typing import Any, Dict, List

from .models import Severity
from .rules import ALL_RULES

PREFIX = "promptlint:"
_STYLE_ONLY = ("PL008", "PL013", "PL019")


def _raise(sev: Severity) -> Severity:
    return {Severity.INFO: Severity.WARNING, Severity.WARNING: Severity.ERROR}.get(sev, sev)


def preset_names() -> List[str]:
    return [PREFIX + n for n in ("recommended", "strict", "all")]


def preset_data(name: str) -> Dict[str, Any]:
    """Raw config dict for a preset; raises KeyError for unknown names."""
    key = name[len(PREFIX):] if name.startswith(PREFIX) else name
    if key == "all":
        rules = {r.id: r.default_severity.value for r in ALL_RULES}
    elif key == "recommended":
        rules = {r.id: ("off" if r.id in _STYLE_ONLY else r.default_severity.value) for r in ALL_RULES}
    elif key == "strict":
        rules = {r.id: _raise(r.default_severity).value for r in ALL_RULES}
    else:
        raise KeyError(name)
    return {"rules": rules}
