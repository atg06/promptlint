"""Content-hash lint cache (OZ-030): ``.promptlintcache`` (JSON).

An entry is reused only when the file's content hash *and* the cache key (rule configuration,
promptlint source fingerprint, extractor mode) are unchanged, so editing a rule, the config or a
file always invalidates the right results.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .config import Config
from .models import Diagnostic, Severity

CACHE_NAME = ".promptlintcache"
_VERSION = 1
_MAX_ENTRIES = 5000
_fingerprint: Optional[str] = None


def source_fingerprint() -> str:
    """Hash of every promptlint source file: any code change invalidates the cache."""
    global _fingerprint
    if _fingerprint is None:
        h = hashlib.sha256()
        root = Path(__file__).resolve().parent
        for p in sorted(root.rglob("*.py")):
            h.update(str(p.relative_to(root)).encode())
            try:
                h.update(p.read_bytes())
            except OSError:
                pass
        _fingerprint = h.hexdigest()
    return _fingerprint


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def config_hash(config: Config) -> str:
    """Stable hash of everything in ``config`` that can change lint results."""
    data = dataclasses.asdict(config)
    data.pop("source", None)
    data.pop("base_dir", None)
    try:
        from . import extract
        from .extract import _yaml
        mode = "pyyaml" if _yaml.USE_PYYAML else "builtin"
        _ = extract
    except Exception:  # pragma: no cover - defensive
        mode = "?"
    try:
        from .plugins import fingerprint
        plug = fingerprint(config)
    except Exception:  # broken plugin: lint will report it; never share cache entries
        plug = "?"
    blob = json.dumps(data, sort_keys=True, default=str) + "|" + source_fingerprint() + "|" + mode + "|" + plug
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _diag_from_dict(d: dict) -> Diagnostic:
    names = {f.name for f in dataclasses.fields(Diagnostic) if f.init}
    if set(d) - names:
        raise ValueError("unknown diagnostic fields")
    d = dict(d)
    d["severity"] = Severity.parse(d["severity"])
    fix = d.get("fix")
    if fix is not None:  # Fix/TextEdit exist from OZ-027 on
        from . import models
        d["fix"] = models.Fix(edits=[models.TextEdit(**e) for e in fix["edits"]],
                              description=fix.get("description", ""))
    return Diagnostic(**d)


class LintCache:
    def __init__(self, path: Optional[str], key: str) -> None:
        self.path = Path(path or CACHE_NAME)
        self.key = key
        self.entries: Dict[str, dict] = {}
        self.touched: set = set()
        self.dirty = False
        self.hits = 0
        self._load()

    def _load(self) -> None:
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(doc, dict) and doc.get("version") == _VERSION and doc.get("key") == self.key \
                and isinstance(doc.get("files"), dict):
            self.entries = doc["files"]

    def get(self, name: str, digest: str) -> Optional[Tuple[List[Diagnostic], int]]:
        e = self.entries.get(name)
        if not e or e.get("hash") != digest:
            return None
        try:
            diags = [_diag_from_dict(d) for d in e["diagnostics"]]
            tokens = int(e["tokens"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        self.touched.add(name)
        self.hits += 1
        return diags, tokens

    def put(self, name: str, digest: str, diags: List[Diagnostic], tokens: int) -> None:
        self.entries[name] = {"hash": digest, "tokens": tokens, "diagnostics": [d.to_dict() for d in diags]}
        self.touched.add(name)
        self.dirty = True

    def save(self) -> None:
        if not self.dirty:
            return
        if len(self.entries) > _MAX_ENTRIES:
            self.entries = {k: v for k, v in self.entries.items() if k in self.touched}
        doc = {"version": _VERSION, "key": self.key, "files": self.entries}
        tmp = self.path.with_name(self.path.name + ".%d.tmp" % os.getpid())
        try:
            tmp.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
            os.replace(str(tmp), str(self.path))
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass
