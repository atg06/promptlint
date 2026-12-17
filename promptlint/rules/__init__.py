"""Rule registry (OZ-001)."""
from __future__ import annotations

from typing import Dict, List, Optional

from .base import Rule
from .pl001 import VagueQuantifier
from .pl002 import ConflictingInstructions
from .pl003 import MissingOutputFormat
from .pl004 import UnsafeInterpolation
from .pl005 import NegativeOnlyInstruction
from .pl006 import TokenBudget
from .pl007 import DuplicateInstruction
from .pl008 import Shouting
from .pl009 import UnclosedTag
from .pl010 import UndefinedPlaceholder
from .pl011 import RelativeTime
from .pl012 import AmbiguousReference
from .pl013 import LongSentence
from .pl014 import RoleConfusion
from .pl015 import InconsistentExamples
from .pl016 import SecretInPrompt
from .pl017 import PiiInPrompt
from .pl018 import TemplateVarMismatch
from .pl019 import PolitenessFiller
from .pl020 import InstructionAfterData

ALL_RULES: List[Rule] = [
    VagueQuantifier(), ConflictingInstructions(), MissingOutputFormat(), UnsafeInterpolation(),
    NegativeOnlyInstruction(), TokenBudget(), DuplicateInstruction(), Shouting(), UnclosedTag(),
    UndefinedPlaceholder(), RelativeTime(), AmbiguousReference(), LongSentence(), RoleConfusion(),
    InconsistentExamples(), SecretInPrompt(), PiiInPrompt(), TemplateVarMismatch(), PolitenessFiller(),
    InstructionAfterData(),
]
RULES_BY_ID: Dict[str, Rule] = {r.id: r for r in ALL_RULES}
#: Rules registered at runtime by plugins and config ``custom_rules`` (OZ-035/036).
EXTRA_RULES: Dict[str, Rule] = {}


def get_rule(key: str) -> Optional[Rule]:
    """Look a rule up by id (case-insensitive) or by name."""
    k = key.strip()
    if k.upper() in RULES_BY_ID:
        return RULES_BY_ID[k.upper()]
    for r in ALL_RULES:
        if r.name == k.lower():
            return r
    for r in EXTRA_RULES.values():
        if r.id.upper() == k.upper() or r.name == k.lower():
            return r
    return None


__all__ = ["Rule", "ALL_RULES", "RULES_BY_ID", "EXTRA_RULES", "get_rule"]
