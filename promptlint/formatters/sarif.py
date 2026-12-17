from __future__ import annotations

import json
from typing import List

from ..models import FileResult, Severity

SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
_LEVEL = {Severity.ERROR: "error", Severity.WARNING: "warning", Severity.INFO: "note"}


def format_sarif(results: List[FileResult], **_: object) -> str:
    from .. import __version__
    from ..rules import ALL_RULES, EXTRA_RULES

    used = {d.rule_id for fr in results for d in fr.diagnostics}
    all_rules = list(ALL_RULES) + [r for r in EXTRA_RULES.values() if r.id in used]  # plugins/custom
    index = {r.id: i for i, r in enumerate(all_rules)}
    rules = [{
        "id": r.id,
        "name": r.name,
        "shortDescription": {"text": r.description},
        "fullDescription": {"text": r.rationale or r.description},
        "defaultConfiguration": {"level": _LEVEL[r.default_severity]},
    } for r in all_rules]
    sarif_results = []
    for fr in results:
        uri = "stdin" if fr.path == "<stdin>" else fr.path
        for d in fr.diagnostics:
            sarif_results.append({
                "ruleId": d.rule_id,
                "ruleIndex": index[d.rule_id],
                "level": _LEVEL[d.severity],
                "message": {"text": d.message},
                "locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": uri},
                    "region": {"startLine": d.line, "startColumn": d.column,
                               "endLine": d.end_line, "endColumn": d.end_column},
                }}],
            })
    doc = {
        "$schema": SCHEMA,
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "promptlint", "version": __version__,
                                "informationUri": "https://github.com/atg06/promptlint", "rules": rules}},
            "results": sarif_results,
        }],
    }
    return json.dumps(doc, indent=2, ensure_ascii=False)
