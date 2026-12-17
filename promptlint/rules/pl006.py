from __future__ import annotations

from ..models import Severity
from ..tokens import estimate_tokens
from .base import Rule


class TokenBudget(Rule):
    id = "PL006"
    name = "token-budget"
    description = "Flags prompts whose estimated token count exceeds a budget."
    default_severity = Severity.WARNING
    rationale = ("Long prompts cost money, add latency and dilute the instructions that matter. "
                 "A budget makes prompt growth visible in code review.")
    bad = "A 6,000-token system prompt with pasted documentation."
    good = "A focused prompt under the budget; move reference material to retrieval."
    options = {"max_tokens": (4000, "Maximum estimated tokens (also settable as top-level `max_tokens`).")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        limit = int(opts["max_tokens"])
        n = estimate_tokens(prompt.text)
        if n <= limit:
            return []
        end = len(prompt.lines[0]) if prompt.lines else 1
        return [self.make(prompt, 0, max(end, 1),
                          "Prompt is about %d tokens, over the budget of %d." % (n, limit),
                          "Trim examples and boilerplate, or raise `max_tokens` if intended.")]
