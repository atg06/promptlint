"""Prompt quality score, 0-100 (OZ-038).

Formula (all integers are rounded at the very end)::

    weighted = 10 * errors + 3 * warnings + 1 * infos
    size     = max(tokens, 100)               # tiny prompts are not over-penalised
    density  = weighted * 100 / size          # weighted findings per 100 tokens
    score    = round(100 * exp(-density / 15))

A file without findings scores 100; any finding caps the score at 99 so "perfect" always means
"nothing found". Normalising by token count makes a long, well-written prompt with one warning
score higher than a three-line prompt with the same warning. The total score uses the same
formula over the sum of all findings and all tokens, i.e. it is token-weighted across files, so
a huge clean file cannot be hidden by tiny bad ones (and vice versa). Rough landmarks for a
100-token prompt: 1 info = 94, 1 warning = 82, 1 error = 51, 3 errors = 14.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, List, Tuple

from .models import FileResult, Severity

WEIGHTS = {Severity.ERROR: 10, Severity.WARNING: 3, Severity.INFO: 1}
MIN_TOKENS = 100
SCALE = 15.0


@dataclass
class FileScore:
    path: str
    score: int
    errors: int
    warnings: int
    infos: int
    tokens: int

    @property
    def findings(self) -> int:
        return self.errors + self.warnings + self.infos


def compute_score(errors: int, warnings: int, infos: int, tokens: int) -> int:
    weighted = (WEIGHTS[Severity.ERROR] * errors + WEIGHTS[Severity.WARNING] * warnings
                + WEIGHTS[Severity.INFO] * infos)
    if weighted <= 0:
        return 100
    density = weighted * 100.0 / max(tokens, MIN_TOKENS)
    return max(0, min(99, int(round(100.0 * math.exp(-density / SCALE)))))


def _counts(result: FileResult) -> Tuple[int, int, int]:
    e = sum(1 for d in result.diagnostics if d.severity is Severity.ERROR)
    w = sum(1 for d in result.diagnostics if d.severity is Severity.WARNING)
    i = sum(1 for d in result.diagnostics if d.severity is Severity.INFO)
    return e, w, i


def score_file(result: FileResult) -> FileScore:
    e, w, i = _counts(result)
    return FileScore(result.path, compute_score(e, w, i, result.tokens), e, w, i, result.tokens)


def score_results(results: Iterable[FileResult]) -> Tuple[int, List[FileScore]]:
    """Return ``(total_score, per_file_scores)``."""
    files = [score_file(r) for r in results]
    total = compute_score(sum(f.errors for f in files), sum(f.warnings for f in files),
                          sum(f.infos for f in files), sum(f.tokens for f in files))
    return total, files
