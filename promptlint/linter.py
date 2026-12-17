"""Linting engine (OZ-001)."""
from __future__ import annotations

import fnmatch
import os
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from . import extract
from .cache import LintCache, config_hash, content_hash
from .config import Config
from .directives import Directives
from .models import Diagnostic, FileResult, Fix, Prompt, TextEdit
from .plugins import rules_for
from .tokens import estimate_tokens, use as _use_tokenizer

# Extensions picked up when a *directory* is scanned and no `include` is configured. Source-code
# formats (.py, .ipynb, .ts, .js, ...) are deliberately absent: they are only linted when named
# explicitly on the command line or when the config's `include` patterns match them.
EXTENSIONS = {".txt", ".md", ".prompt", ".j2", ".jinja", ".jinja2", ".yaml", ".yml", ".json"}
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".tox"}
_LINE_REF = re.compile(r"\bline (\d+)")
_SKIP_FILES = {".promptlintrc.json"}


def lint_text(text: str, path: str = "<stdin>", config: Optional[Config] = None) -> List[Diagnostic]:
    config = config or Config()
    _use_tokenizer(config.tokenizer)
    rules = rules_for(config)  # also registers plugin/custom rules (needed to parse directives)
    prompt = Prompt.from_text(text, path)
    directives = Directives(prompt)
    out: List[Diagnostic] = []
    for rule in rules:
        setting = config.setting(rule.id)
        if not setting.enabled:
            continue
        options = dict(setting.options)
        if rule.id == "PL006" and "max_tokens" not in options and config.max_tokens:
            options["max_tokens"] = config.max_tokens
        for d in rule.check(prompt, options):
            if setting.severity is not None:
                d.severity = setting.severity
            if not directives.is_disabled(d.rule_id, d.line):
                out.append(d)
    out.sort(key=lambda d: (d.line, d.column, d.rule_id))
    return out


def _matches(path: str, patterns: Iterable[str]) -> bool:
    posix = path.replace(os.sep, "/")
    name = posix.rsplit("/", 1)[-1]
    for p in patterns:
        if fnmatch.fnmatch(posix, p) or fnmatch.fnmatch(name, p) or fnmatch.fnmatch(posix, "*/" + p):
            return True
    return False


def collect_files(paths: Iterable[str], config: Optional[Config] = None) -> List[Path]:
    config = config or Config()
    files: List[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            if not _matches(str(p), config.exclude):
                files.append(p)
        elif p.is_dir():
            for root, dirs, names in os.walk(str(p)):
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS and not d.startswith("."))
                for n in sorted(names):
                    fp = Path(root) / n
                    ext = fp.suffix.lower()
                    if n in _SKIP_FILES:
                        continue
                    if ext not in EXTENSIONS and not (
                            config.include and ext in extract.EXTRACT_EXTENSIONS):
                        continue
                    s = str(fp)
                    if _matches(s, config.exclude):
                        continue
                    if config.include and not _matches(s, config.include):
                        continue
                    files.append(fp)
        else:
            raise FileNotFoundError(raw)
    seen = set()
    unique = []
    for f in files:
        key = str(f.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return unique


# Replacement text that is safe to splice into a string literal of any supported file type
# (no quotes, backslashes, newlines, braces, YAML/JSON structural characters).
_SAFE_REPLACEMENT = re.compile(r"^[\w .,;!?()\-/]*$")


def map_fix_to_source(seg, fix: Fix, source: "extract.Source") -> Optional[Fix]:
    """Translate a segment-relative ``fix`` to offsets of the original file, or ``None`` if unsafe.

    Safe means: every character an edit removes is copied 1:1 from the file (no escape sequences,
    no YAML folding/indentation, no placeholders) and the replacement contains only harmless
    characters, so the file's string literal stays valid. Insertions are anchored at a character
    that is itself copied 1:1.
    """
    pm = seg.pos_map
    text = seg.text
    edits: List[TextEdit] = []
    for e in fix.edits:
        a, b = e.start_offset, e.end_offset
        if not (0 <= a <= b <= len(text)) or not _SAFE_REPLACEMENT.match(e.replacement):
            return None
        if a == b:
            if a >= len(text):
                return None
            base = source.offset(*pm[a])
            if not (base < len(source.text) and source.text[base] == text[a]):
                return None
            edits.append(TextEdit(base, base, e.replacement))
            continue
        base = source.offset(*pm[a])
        for i in range(a, b):
            off = source.offset(*pm[i])
            if off != base + (i - a) or off >= len(source.text) or source.text[off] != text[i]:
                return None
        if b < len(text) and source.offset(*pm[b]) != base + (b - a):
            return None  # the text after the edit is not adjacent in the file (YAML indentation, escapes...)
        edits.append(TextEdit(base, base + (b - a), e.replacement))
    return Fix(edits, fix.description)


def lint_source(text: str, path: str, config: Optional[Config] = None,
                keep_fixes: bool = False) -> Tuple[List[Diagnostic], int]:
    """Lint one file's text, using the extractor for its extension (OZ-029).

    Returns (diagnostics in original-file coordinates, estimated tokens). Files without an
    extractor (.txt, .prompt, .j2, .md without frontmatter, ...) are linted as plain text, exactly
    as before. Autofixes of extracted segments are dropped (their offsets would not match the
    file) unless ``keep_fixes`` is set: then each fix is translated to original-file offsets when
    that is provably safe (see :func:`map_fix_to_source`) and dropped otherwise. Structured files lint only the prompt strings found in them; a Python file with no
    prompts quietly yields no findings. Unparsable YAML/JSON falls back to plain-text linting.
    """
    config = config or Config()
    segments = extract.extract_segments(path, text)
    if segments is None:
        return lint_text(text, path, config), estimate_tokens(text)
    diags: List[Diagnostic] = []
    tokens = 0
    source = extract.Source(text) if keep_fixes else None
    for seg in segments:
        for d in lint_text(seg.text, path, config):
            seg.remap(d)
            d.message = _LINE_REF.sub(lambda m: "line %d" % seg.locate(int(m.group(1)), 1)[0], d.message)
            if getattr(d, "fix", None) is not None:
                # edit offsets refer to the segment, not the file: translate or drop
                d.fix = map_fix_to_source(seg, d.fix, source) if source is not None else None
                if d.fix is None and source is not None:
                    d.fix_unsafe = True  # type: ignore[attr-defined]  # a fix existed but cannot be mapped safely
            diags.append(d)
        tokens += estimate_tokens(seg.text)
    diags.sort(key=lambda d: (d.line, d.column, d.rule_id))
    return diags, tokens


def _worker(job: Tuple[str, str, Config]) -> Tuple[List[Diagnostic], int]:
    shown, text, config = job
    return lint_source(text, shown, config)


def _read(f: Path) -> Tuple[bytes, str]:
    data = f.read_bytes()
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return data, text


def lint_paths(paths: Iterable[str], config: Optional[Config] = None, jobs: Optional[int] = 1,
               use_cache: bool = False, cache_path: Optional[str] = None) -> List[FileResult]:
    """Lint files and directories.

    Directories are scanned for ``EXTENSIONS`` only (text prompts, markdown, YAML, JSON); source
    files such as ``.py``, ``.ipynb``, ``.ts`` and ``.js`` are NOT part of the default scan. They
    are linted when passed explicitly as paths, or when ``config.include`` is set and matches
    them while scanning a directory. Python/JS/ipynb files are reduced to their prompt strings
    first (see :mod:`promptlint.extract`) and findings point at the original file positions.

    ``jobs``: 1 (default) runs serially, N > 1 uses N worker processes, 0/None uses all CPUs.
    ``use_cache``: reuse results from ``.promptlintcache`` (``cache_path`` to relocate it) for
    files whose content hash and rule configuration are unchanged.
    """
    config = config or Config()
    files = collect_files(paths, config)
    if jobs is None or jobs == 0:
        jobs = os.cpu_count() or 1
    cache = LintCache(cache_path, config_hash(config)) if use_cache else None

    shown_names: List[str] = []
    slots: List[Optional[Tuple[List[Diagnostic], int]]] = []
    pending: List[Tuple[int, str, str, Config]] = []
    digests = {}
    for f in files:
        shown = str(f).replace(os.sep, "/")
        data, text = _read(f)
        shown_names.append(shown)
        hit = None
        if cache is not None:
            digests[shown] = content_hash(data)
            hit = cache.get(shown, digests[shown])
        slots.append(hit)
        if hit is None:
            pending.append((len(slots) - 1, shown, text, config))

    computed: List[Tuple[List[Diagnostic], int]] = []
    jobs_list = [(s, t, c) for (_, s, t, c) in pending]
    if jobs > 1 and len(jobs_list) > 1:
        try:
            with ProcessPoolExecutor(max_workers=min(jobs, len(jobs_list))) as pool:
                computed = list(pool.map(_worker, jobs_list, chunksize=max(1, len(jobs_list) // (jobs * 4))))
        except Exception:  # sandboxes without process support: fall back to serial
            computed = []
    if len(computed) != len(jobs_list):
        computed = [_worker(j) for j in jobs_list]

    for (idx, shown, _, _), res in zip(pending, computed):
        slots[idx] = res
        if cache is not None:
            cache.put(shown, digests[shown], res[0], res[1])
    if cache is not None:
        cache.save()
    return [FileResult(name, slot[0], slot[1]) for name, slot in zip(shown_names, slots)]  # type: ignore[index]
