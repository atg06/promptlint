from __future__ import annotations

import json
from typing import List

from ..models import FileResult, Severity


def format_json(results: List[FileResult], show_score: bool = False, scores=None, **_: object) -> str:
    from .. import __version__

    counts = {s.value: 0 for s in Severity}
    files = []
    for r in results:
        for d in r.diagnostics:
            counts[d.severity.value] += 1
        files.append({"file": r.path, "tokens": r.tokens, "diagnostics": [d.to_dict() for d in r.diagnostics]})
    if show_score:
        from ..score import score_results

        total, per_file = scores or score_results(results)
        for entry, fs in zip(files, per_file):
            entry["score"] = fs.score
    doc = {
        "tool": "promptlint",
        "version": __version__,
        "results": files,
        "summary": {"files": len(results), "errors": counts["error"],
                    "warnings": counts["warning"], "infos": counts["info"]},
    }
    if show_score:
        doc["summary"]["score"] = total
    return json.dumps(doc, indent=2, ensure_ascii=False)
