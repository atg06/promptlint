from __future__ import annotations

import os
from typing import List, Optional

from ..models import FileResult, Severity

_COLORS = {Severity.ERROR: "31", Severity.WARNING: "33", Severity.INFO: "36"}


def should_color(stream=None, env=None) -> bool:
    """Colour only on a TTY and when NO_COLOR is unset or empty."""
    env = os.environ if env is None else env
    if env.get("NO_COLOR"):
        return False
    return bool(stream is not None and hasattr(stream, "isatty") and stream.isatty())


def format_stylish(results: List[FileResult], color: bool = False, show_tokens: bool = False,
                   show_score: bool = False, scores=None, **_: object) -> str:
    def paint(text: str, code: str) -> str:
        return "\033[%sm%s\033[0m" % (code, text) if color else text

    lines: List[str] = []
    counts = {s: 0 for s in Severity}
    for r in results:
        if not r.diagnostics and not show_tokens:
            continue
        lines.append(paint(r.path, "4"))
        for d in r.diagnostics:
            counts[d.severity] += 1
            lines.append("  %s  %s  %s  %s" % (
                paint("%d:%d" % (d.line, d.column), "2"),
                paint("%-7s" % d.severity.value, _COLORS[d.severity]),
                d.message,
                paint(d.rule_id, "2")))
            if d.fix_hint:
                lines.append(paint("            hint: " + d.fix_hint, "2"))
        if show_tokens:
            lines.append(paint("  ~%d tokens" % r.tokens, "2"))
        lines.append("")
    total = sum(counts.values())
    if total:
        lines.append(paint("x %d problem%s (%d error%s, %d warning%s, %d info)" % (
            total, "" if total == 1 else "s",
            counts[Severity.ERROR], "" if counts[Severity.ERROR] == 1 else "s",
            counts[Severity.WARNING], "" if counts[Severity.WARNING] == 1 else "s",
            counts[Severity.INFO]), "31" if counts[Severity.ERROR] else "33"))
    else:
        lines.append(paint("No problems found in %d file%s." % (len(results), "" if len(results) == 1 else "s"), "32"))
    if show_score:
        from ..score import score_results

        total, per_file = scores or score_results(results)
        lines.append("")
        lines.append(paint("Quality score", "4"))
        for fs in per_file:
            lines.append("  %3d/100  %s" % (fs.score, fs.path))
        lines.append(paint("  %3d/100  TOTAL" % total, "32" if total >= 90 else "33" if total >= 70 else "31"))
    return "\n".join(lines)
