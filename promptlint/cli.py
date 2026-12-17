"""Command line interface (OZ-014, OZ-033, OZ-037..040).

Exit codes: 0 ok, 1 findings / score gate failed, 2 usage or configuration error.

Sub commands: ``promptlint init`` and ``promptlint lsp``. Any other first argument is treated as
before: ``promptlint [options] [paths]``. (A path literally named ``init`` or ``lsp`` must be
written ``./init``.)
"""
from __future__ import annotations

import argparse
import difflib
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import __version__
from . import baseline as _baseline
from . import plugins as _plugins
from . import tokens as _tokens
from .config import Config, ConfigError, RC_NAME, load_config
from .fixer import apply_fixes
from .formatters import FORMATTERS, format_results
from .formatters.stylish import should_color
from .linter import collect_files, lint_paths, lint_source, lint_text
from .models import FileResult, Severity
from .rules import ALL_RULES, get_rule
from .score import score_results

MAX_FIX_PASSES = 10
INIT_CONFIG = """{
  "extends": ["promptlint:recommended"],
  "max_tokens": 4000,
  "exclude": [],
  "rules": {}
}
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="promptlint", description="ESLint for LLM prompts.",
        epilog="Sub commands: 'promptlint init' writes %s; 'promptlint lsp' starts the language server." % RC_NAME)
    p.add_argument("paths", nargs="*", help="files or directories to lint")
    p.add_argument("-f", "--format", choices=sorted(FORMATTERS), default="stylish")
    p.add_argument("-o", "--output", metavar="FILE", help="write the report to FILE instead of stdout")
    p.add_argument("-c", "--config", help="path to .promptlintrc.json or a pyproject.toml/TOML file")
    p.add_argument("--max-warnings", type=int, default=-1, metavar="N",
                   help="exit 1 if there are more than N warnings (default: unlimited)")
    p.add_argument("--quiet", action="store_true", help="report errors only (hide warnings and info)")
    p.add_argument("--list-rules", action="store_true", help="list all rules and exit")
    p.add_argument("--explain", metavar="RULE", help="explain a rule (id or name) and exit")
    p.add_argument("--stdin", action="store_true", help="read the prompt from standard input")
    p.add_argument("--stdin-filename", default="<stdin>", help="name to report for stdin input")
    p.add_argument("--tokens", action="store_true", help="show estimated token counts")
    p.add_argument("--tokenizer", choices=list(_tokens.CHOICES), default="heuristic",
                   help="token counter: heuristic (default), tiktoken (exact, needs the package) or auto")
    p.add_argument("--jobs", type=int, default=1, metavar="N",
                   help="lint files in N parallel processes (default 1; 0 = all CPUs)")
    p.add_argument("--no-cache", action="store_true", help="do not read or write .promptlintcache")
    p.add_argument("--no-color", action="store_true", help="disable coloured output")
    g = p.add_argument_group("autofix")
    g.add_argument("--fix", action="store_true", help="apply automatic fixes to the files in place")
    g.add_argument("--fix-dry-run", action="store_true", help="show the fixes as a diff, change nothing")
    g = p.add_argument_group("baseline")
    g.add_argument("--baseline-create", metavar="FILE", help="write all current findings to FILE and exit 0")
    g.add_argument("--baseline", metavar="FILE", help="ignore findings recorded in the baseline FILE")
    g = p.add_argument_group("score")
    g.add_argument("--score", action="store_true", help="show the 0-100 quality score (per file and total)")
    g.add_argument("--min-score", type=int, metavar="N", help="exit 1 if the total quality score is below N")
    p.add_argument("--watch", action="store_true", help="re-lint whenever files change (Ctrl+C to stop)")
    p.add_argument("--watch-interval", type=float, default=1.0, metavar="SEC", help=argparse.SUPPRESS)
    p.add_argument("--version", action="version", version="promptlint " + __version__)
    return p


def _list_rules(rules) -> str:
    return "\n".join("%s  %-7s  %-26s %s" % (r.id, r.default_severity.value, r.name, r.description)
                     for r in rules)


def _explain(rule) -> str:
    lines = ["%s  %s  (default: %s)" % (rule.id, rule.name, rule.default_severity.value), "",
             rule.description, "", "Why it matters:", "  " + rule.rationale, "",
             "Bad:", "  " + rule.bad.replace("\n", "\n  "), "", "Good:", "  " + rule.good.replace("\n", "\n  ")]
    if rule.options:
        lines += ["", "Options:"]
        for k, (default, doc) in rule.options.items():
            lines.append("  %s (default: %r): %s" % (k, default, doc))
    return "\n".join(lines)


def _err(msg: str) -> None:
    print(msg, file=sys.stderr)


# --- sub commands ------------------------------------------------------------------------------
def _cmd_init(argv: List[str]) -> int:
    p = argparse.ArgumentParser(prog="promptlint init", description="Create %s." % RC_NAME)
    p.add_argument("--dir", default=".", help="directory to create the file in (default: current)")
    args = p.parse_args(argv)
    target = Path(args.dir) / RC_NAME
    if target.exists():
        _err("promptlint: %s already exists; not overwriting" % target)
        return 2
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(str(target), "x", encoding="utf-8", newline="\n") as fh:
            fh.write(INIT_CONFIG)
    except FileExistsError:
        _err("promptlint: %s already exists; not overwriting" % target)
        return 2
    except OSError as exc:
        _err("promptlint: cannot write %s: %s" % (target, exc))
        return 2
    print("Created %s" % target)
    return 0


def _cmd_lsp(argv: List[str]) -> int:
    from .lsp.server import main as lsp_main

    return int(lsp_main(argv) or 0)


# --- autofix (OZ-033) --------------------------------------------------------------------------
def _structure_ok(path: str, before: str, after: str) -> bool:
    """A fixed structured file must still parse like the original did."""
    from . import extract

    ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    try:
        if ext == ".json":
            import json
            json.loads(after)
        elif ext in (".py", ".pyi"):
            compile(after, path, "exec")
    except (ValueError, SyntaxError):
        return False
    return (extract.extract_segments(path, before) is None) == (extract.extract_segments(path, after) is None)


def fix_text(text: str, path: str, config: Config) -> Tuple[str, int, int]:
    """Apply fixes repeatedly (at most ``MAX_FIX_PASSES`` passes, stop at a fixed point).

    Returns ``(new_text, applied_fix_count, unsafe_skipped)``. Plain-text files use the rule
    offsets directly. For files that go through an extractor (.py, .json, .yaml, ...) a fix is
    applied only when it can be mapped to the original file 1:1 (see linter.map_fix_to_source);
    the rest are counted in ``unsafe_skipped`` and left alone.
    """
    cur = text
    applied = 0
    skipped = 0
    for _ in range(MAX_FIX_PASSES):
        diags, _tok = lint_source(cur, path, config, keep_fixes=True)
        skipped = sum(1 for d in diags if getattr(d, "fix_unsafe", False))
        new, n = apply_fixes(cur, diags)
        if n == 0 or new == cur:
            break
        if not _structure_ok(path, cur, new):
            _err("promptlint: %s: a fix would break the file structure; stopped" % path)
            break
        cur = new
        applied += n
    return cur, applied, skipped


def _write_back(path: Path, original_bytes: bytes, new_text: str) -> None:
    crlf = b"\r\n" in original_bytes
    data = (new_text.replace("\n", "\r\n") if crlf else new_text).encode("utf-8")
    target = os.path.realpath(str(path))
    tmp = target + ".promptlint-tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        os.chmod(tmp, os.stat(target).st_mode & 0o7777)
    except OSError:
        pass
    os.replace(tmp, target)


def _run_fix(paths: List[str], config: Config, dry_run: bool, diff_out) -> Tuple[Dict[str, str], int, int, int]:
    """Fix every collected file. Returns (fixed_text_by_shown_name, files_changed, fixes, unsafe)."""
    fixed: Dict[str, str] = {}
    changed = fixes = unsafe = 0
    for f in collect_files(paths, config):
        shown = str(f).replace(os.sep, "/")
        raw = f.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            _err("promptlint: %s: not valid UTF-8, fixes skipped" % shown)
            continue
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        new, n, skipped = fix_text(text, shown, config)
        unsafe += skipped
        if skipped:
            _err("promptlint: %s: %d fix%s skipped (cannot be applied safely inside the file's string syntax)"
                 % (shown, skipped, "" if skipped == 1 else "es"))
        if n == 0 or new == text:
            continue
        changed += 1
        fixes += n
        fixed[shown] = new
        if dry_run:
            diff = difflib.unified_diff(text.splitlines(), new.splitlines(), "a/" + shown, "b/" + shown, lineterm="")
            print("\n".join(diff), file=diff_out)
        else:
            _write_back(f, raw, new)
    return fixed, changed, fixes, unsafe


# --- main flow ---------------------------------------------------------------------------------
def _try_config(path: Optional[str]) -> Config:
    try:
        return load_config(path, Path.cwd())
    except ConfigError:
        return Config()


def _validate(args, parser) -> Optional[str]:
    if args.jobs < 0:
        return "--jobs must be >= 0"
    if args.max_warnings < -1:
        return "--max-warnings must be >= 0"
    if args.min_score is not None and not 0 <= args.min_score <= 100:
        return "--min-score must be between 0 and 100"
    if args.watch_interval <= 0:
        return "--watch-interval must be > 0"
    if args.fix and args.fix_dry_run:
        return "--fix and --fix-dry-run are mutually exclusive"
    if (args.fix or args.fix_dry_run) and args.stdin:
        return "--fix cannot be combined with --stdin"
    if args.baseline_create and args.baseline:
        return "--baseline-create and --baseline are mutually exclusive"
    if args.watch:
        if args.stdin:
            return "--watch cannot be combined with --stdin"
        if args.fix or args.fix_dry_run or args.baseline_create:
            return "--watch cannot be combined with --fix, --fix-dry-run or --baseline-create"
        if not args.paths:
            return "--watch needs paths to watch"
    return None


def _emit(text: str, args) -> bool:
    if args.output:
        try:
            out = Path(args.output)
            if out.parent and not out.parent.exists():
                out.parent.mkdir(parents=True, exist_ok=True)
            with open(str(out), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text + ("\n" if text and not text.endswith("\n") else ""))
        except OSError as exc:
            _err("promptlint: cannot write %s: %s" % (args.output, exc))
            return False
        return True
    if text:
        print(text)
    return True


def _execute(args, config: Config) -> int:
    """One lint run (used once, or repeatedly by --watch). Returns the exit code."""
    texts: Dict[str, str] = {}
    results: List[FileResult] = []
    do_fix = args.fix or args.fix_dry_run
    try:
        if args.paths and do_fix:
            diff_out = sys.stdout if (args.format == "stylish" or args.output) else sys.stderr
            fixed, changed, fixes, _unsafe = _run_fix(args.paths, config, args.fix_dry_run, diff_out)
            verb = "would fix" if args.fix_dry_run else "fixed"
            _err("promptlint: %s %d problem%s in %d file%s" % (verb, fixes, "" if fixes == 1 else "s",
                                                               changed, "" if changed == 1 else "s"))
            if args.fix_dry_run:  # report what would remain after the fixes
                for f in collect_files(args.paths, config):
                    shown = str(f).replace(os.sep, "/")
                    text = fixed.get(shown)
                    if text is None:
                        text = f.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
                    diags, toks = lint_source(text, shown, config)
                    texts[shown] = text
                    results.append(FileResult(shown, diags, toks))
            else:
                results.extend(lint_paths(args.paths, config, jobs=args.jobs, use_cache=not args.no_cache))
        elif args.paths:
            results.extend(lint_paths(args.paths, config, jobs=args.jobs, use_cache=not args.no_cache))
    except FileNotFoundError as exc:
        _err("promptlint: no such file or directory: %s" % exc)
        return 2
    if args.stdin:
        text = sys.stdin.read()
        texts[args.stdin_filename] = text
        results.append(FileResult(args.stdin_filename, lint_text(text, args.stdin_filename, config),
                                  _tokens.estimate_tokens(text)))

    if args.baseline_create:
        try:
            n = _baseline.create(args.baseline_create, results, texts)
        except _baseline.BaselineError as exc:
            _err("promptlint: %s" % exc)
            return 2
        _err("promptlint: baseline with %d finding%s written to %s" % (n, "" if n == 1 else "s", args.baseline_create))
        return 0
    if args.baseline:
        try:
            known = _baseline.load(args.baseline)
        except _baseline.BaselineError as exc:
            _err("promptlint: %s" % exc)
            return 2
        results, suppressed = _baseline.apply(results, known, texts)
        if suppressed:
            _err("promptlint: %d baselined finding%s ignored" % (suppressed, "" if suppressed == 1 else "s"))

    want_score = args.score or args.min_score is not None or args.format == "html"
    scores = score_results(results) if want_score else None  # always from ALL findings, even with --quiet
    if args.quiet:
        results = [FileResult(r.path, [d for d in r.diagnostics if d.severity is Severity.ERROR], r.tokens)
                   for r in results]

    color = (not args.no_color) and not args.output and should_color(sys.stdout)
    kwargs: Dict[str, object] = {}
    if args.format == "stylish":
        kwargs = {"color": color, "show_tokens": args.tokens, "show_score": args.score, "scores": scores}
    elif args.format == "json":
        kwargs = {"show_score": args.score, "scores": scores}
    elif args.format == "html":
        kwargs = {"texts": texts, "scores": scores}
    output = format_results(args.format, results, **kwargs)
    if not _emit(output, args):
        return 2
    if args.output:
        _err("promptlint: report written to %s" % args.output)
    if args.score and scores is not None and args.format not in ("stylish", "json"):
        _err("promptlint: quality score %d/100" % scores[0])

    diags = [d for r in results for d in r.diagnostics]
    errors = sum(1 for d in diags if d.severity is Severity.ERROR)
    warnings = sum(1 for d in diags if d.severity is Severity.WARNING)
    code = 0
    if errors or (args.max_warnings >= 0 and warnings > args.max_warnings):
        code = 1
    if args.min_score is not None and scores is not None and scores[0] < args.min_score:
        _err("promptlint: quality score %d is below --min-score %d" % (scores[0], args.min_score))
        code = 1
    return code


def _snapshot(args, config: Config) -> Dict[str, Tuple[float, int]]:
    snap: Dict[str, Tuple[float, int]] = {}
    try:
        files = [str(f) for f in collect_files(args.paths, config)]
    except FileNotFoundError:
        files = []
    if config.source and os.path.isfile(config.source):
        files.append(config.source)
    if args.config and os.path.isfile(args.config):
        files.append(args.config)
    for f in files:
        try:
            st = os.stat(f)
            snap[f] = (st.st_mtime, st.st_size)
        except OSError:
            pass
    return snap


def _watch(args, config: Config) -> int:
    code = _execute(args, config)
    last = _snapshot(args, config)
    _err("promptlint: watching %s (Ctrl+C to stop)" % ", ".join(args.paths))
    try:
        while True:
            time.sleep(args.watch_interval)
            now = _snapshot(args, config)
            if now == last:
                continue
            changed_cfg = any(k == config.source or k == args.config for k in now if now.get(k) != last.get(k))
            last = now
            if changed_cfg:
                _plugins.reset()
                try:
                    config = _with_tokenizer(load_config(args.config, Path.cwd()), args)
                except (ConfigError, _tokens.TokenizerError) as exc:
                    _err("promptlint: config error: %s" % exc)
                    continue
            _err("promptlint: change detected, linting again (%s)" % time.strftime("%H:%M:%S"))
            code = _execute(args, config)
    except KeyboardInterrupt:
        _err("\npromptlint: watch stopped")
        return 0
    return code  # pragma: no cover


def _with_tokenizer(config: Config, args) -> Config:
    config.tokenizer = _tokens.resolve_tokenizer(args.tokenizer)
    return config


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "init":
        return _cmd_init(argv[1:])
    if argv and argv[0] == "lsp":
        return _cmd_lsp(argv[1:])

    parser = build_parser()
    args = parser.parse_args(argv)  # argparse exits with 2 on usage errors

    if args.list_rules:
        print(_list_rules(list(ALL_RULES) + list(_plugins.rules_for(_try_config(args.config))[len(ALL_RULES):])))
        return 0
    if args.explain:
        _plugins.rules_for(_try_config(args.config))
        rule = get_rule(args.explain)
        if rule is None:
            _err("promptlint: unknown rule %r" % args.explain)
            return 2
        print(_explain(rule))
        return 0
    if not args.paths and not args.stdin:
        parser.print_usage(sys.stderr)
        _err("promptlint: error: no input; pass paths or --stdin")
        return 2
    problem = _validate(args, parser)
    if problem:
        _err("promptlint: error: %s" % problem)
        return 2

    try:
        config = _with_tokenizer(load_config(args.config, Path.cwd()), args)
    except ConfigError as exc:
        _err("promptlint: config error: %s" % exc)
        return 2
    except _tokens.TokenizerError as exc:
        _err("promptlint: tokenizer error: %s" % exc)
        return 2
    _tokens.use(config.tokenizer)

    if args.watch:
        return _watch(args, config)
    return _execute(args, config)
