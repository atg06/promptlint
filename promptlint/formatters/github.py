from __future__ import annotations

from typing import List

from ..models import FileResult, Severity

_LEVEL = {Severity.ERROR: "error", Severity.WARNING: "warning", Severity.INFO: "notice"}


def _data(s: str) -> str:
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _prop(s: str) -> str:
    return _data(s).replace(":", "%3A").replace(",", "%2C")


def format_github(results: List[FileResult], **_: object) -> str:
    out = []
    for r in results:
        for d in r.diagnostics:
            out.append("::%s file=%s,line=%d,col=%d,endLine=%d,endColumn=%d,title=%s::%s" % (
                _LEVEL[d.severity], _prop(r.path), d.line, d.column, d.end_line, d.end_column,
                _prop("promptlint " + d.rule_id), _data(d.message)))
    return "\n".join(out)
