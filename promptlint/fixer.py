"""Apply autofixes carried by diagnostics (OZ-027)."""
from __future__ import annotations

from typing import Iterable, List, Tuple

from .models import Diagnostic, TextEdit


def _valid(edits: List[TextEdit], size: int) -> bool:
    if not edits:
        return False
    for e in edits:
        if not (0 <= e.start_offset <= e.end_offset <= size):
            return False
    return True


def _overlap(a: TextEdit, b: TextEdit) -> bool:
    if a.start_offset == a.end_offset and b.start_offset == b.end_offset:
        return a.start_offset == b.start_offset
    return a.start_offset < b.end_offset and b.start_offset < a.end_offset


def apply_fixes(text: str, diagnostics: Iterable[Diagnostic]) -> Tuple[str, int]:
    """Apply the fixes of ``diagnostics`` to ``text``.

    All offsets refer to the ORIGINAL ``text``. A fix is applied atomically: if any of its edits is
    invalid or overlaps an edit that was already accepted, the whole fix is skipped. Fixes are
    considered in order of their first edit offset (ties keep input order). Returns
    ``(new_text, applied_count)`` where the count is the number of fixes applied.
    """
    fixes = []
    for idx, d in enumerate(diagnostics):
        fx = getattr(d, "fix", None)
        if fx is None:
            continue
        edits = list(getattr(fx, "edits", fx))
        if not _valid(edits, len(text)):
            continue
        fixes.append((min(e.start_offset for e in edits), idx, edits))
    fixes.sort(key=lambda t: (t[0], t[1]))
    accepted: List[TextEdit] = []
    applied = 0
    for _, _, edits in fixes:
        own: List[TextEdit] = []
        ok = True
        for e in edits:
            if any(_overlap(e, o) for o in own) or any(_overlap(e, o) for o in accepted):
                ok = False
                break
            own.append(e)
        if ok:
            accepted.extend(own)
            applied += 1
    if not accepted:
        return text, 0
    out = text
    for e in sorted(accepted, key=lambda e: (e.start_offset, e.end_offset), reverse=True):
        out = out[:e.start_offset] + e.replacement + out[e.end_offset:]
    return out, applied
