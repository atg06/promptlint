"""Baseline files (OZ-037): accept today's findings, fail only on new ones.

Fingerprint = sha256 of (rule id, normalised path, whitespace-normalised text of the finding's
line, occurrence number). The occurrence number counts identical (rule, path, line text) findings
in file order, so two copies of the same bad line are two separate baseline entries. Line numbers
are NOT part of the fingerprint: inserting or removing lines elsewhere in the file keeps the
baseline valid. Editing the offending line itself makes the finding "new" again.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .models import Diagnostic, FileResult

VERSION = 1


class BaselineError(Exception):
    """Unreadable or invalid baseline file (the CLI maps it to exit code 2)."""


def normalize_line(text: str) -> str:
    return " ".join(text.split())


def normalize_path(path: str) -> str:
    p = path.replace("\\", "/")
    if p.startswith("<"):
        return p
    try:
        pp = Path(p)
        if pp.is_absolute():
            p = pp.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except (ValueError, OSError):
        pass
    while p.startswith("./"):
        p = p[2:]
    return p


def _default_reader(path: str) -> str:
    try:
        data = Path(path).read_bytes()
    except OSError:
        return ""
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def fingerprint(rule: str, path: str, line_text: str, occurrence: int) -> str:
    raw = "\0".join((rule, normalize_path(path), normalize_line(line_text), str(occurrence)))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def compute(results: Iterable[FileResult], texts: Optional[Dict[str, str]] = None,
            reader: Callable[[str], str] = _default_reader) -> List[Tuple[Diagnostic, str, Dict[str, object]]]:
    """Fingerprint every diagnostic: list of ``(diagnostic, fingerprint, entry_dict)`` in input order."""
    texts = texts or {}
    out: List[Tuple[Diagnostic, str, Dict[str, object]]] = []
    for r in results:
        text = texts.get(r.path)
        if text is None:
            text = reader(r.path)
        lines = text.split("\n")
        seen: Counter = Counter()
        order = sorted(range(len(r.diagnostics)), key=lambda i: (r.diagnostics[i].line,
                                                                 r.diagnostics[i].column, r.diagnostics[i].rule_id))
        by_index: Dict[int, Tuple[str, Dict[str, object]]] = {}
        for i in order:
            d = r.diagnostics[i]
            line_text = lines[d.line - 1] if 1 <= d.line <= len(lines) else ""
            key = (d.rule_id, normalize_path(r.path), normalize_line(line_text))
            occ = seen[key]
            seen[key] += 1
            fp = fingerprint(d.rule_id, r.path, line_text, occ)
            by_index[i] = (fp, {"fingerprint": fp, "rule": d.rule_id, "path": normalize_path(r.path),
                                "occurrence": occ, "line_text": normalize_line(line_text)[:200]})
        for i, d in enumerate(r.diagnostics):
            fp, entry = by_index[i]
            out.append((d, fp, entry))
    return out


def create(file: str, results: Iterable[FileResult], texts: Optional[Dict[str, str]] = None) -> int:
    """Write a baseline for ``results``; returns the number of entries."""
    from . import __version__

    entries = [e for _, _, e in compute(results, texts)]
    entries.sort(key=lambda e: (str(e["path"]), str(e["rule"]), str(e["line_text"]), int(e["occurrence"])))  # type: ignore[arg-type]
    doc = {"tool": "promptlint", "version": __version__, "baseline_version": VERSION, "entries": entries}
    tmp = file + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, file)
    except OSError as exc:
        raise BaselineError("cannot write baseline %s: %s" % (file, exc)) from None
    return len(entries)


def load(file: str) -> "set[str]":
    try:
        doc = json.loads(Path(file).read_text(encoding="utf-8"))
    except OSError as exc:
        raise BaselineError("cannot read baseline %s: %s" % (file, exc)) from None
    except ValueError as exc:
        raise BaselineError("baseline %s is not valid JSON: %s" % (file, exc)) from None
    entries = doc.get("entries") if isinstance(doc, dict) else None
    if not isinstance(entries, list):
        raise BaselineError("baseline %s: missing 'entries' list" % file)
    fps = set()
    for e in entries:
        fp = e.get("fingerprint") if isinstance(e, dict) else None
        if not isinstance(fp, str):
            raise BaselineError("baseline %s: entry without fingerprint" % file)
        fps.add(fp)
    return fps


def apply(results: List[FileResult], known: "set[str]", texts: Optional[Dict[str, str]] = None
          ) -> Tuple[List[FileResult], int]:
    """Drop findings present in the baseline. Returns ``(new_results, suppressed_count)``."""
    fp_of = {id(d): fp for d, fp, _ in compute(results, texts)}
    suppressed = 0
    out: List[FileResult] = []
    for r in results:
        keep = []
        for d in r.diagnostics:
            if fp_of[id(d)] in known:
                suppressed += 1
            else:
                keep.append(d)
        out.append(FileResult(r.path, keep, r.tokens))
    return out, suppressed
