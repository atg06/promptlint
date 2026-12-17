# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-17

### Added

- Ten new rules, PL011 through PL020: `relative-time`, `ambiguous-reference`, `long-sentence`, `role-confusion`, `inconsistent-examples`, `secret-in-prompt`, `pii-in-prompt`, `template-var-mismatch`, `politeness-filler`, and `instruction-after-data`. Rules PL001, PL005, PL011, and PL019 also recognise Turkish, German, Spanish, and French.
- Autofix for PL004, PL007, PL008, and PL019 with `--fix` (in place) and `--fix-dry-run` (diff only). Fixes are applied in up to 10 passes and are skipped when they cannot be applied safely. `Diagnostic.fix` carries a `Fix` made of `TextEdit` objects, and `promptlint.fixer.apply_fixes()` applies them from Python.
- Presets and inheritance through `extends`: `promptlint:recommended`, `promptlint:strict`, `promptlint:all`, or a path to another config file.
- Custom regular-expression rules through `custom_rules` in the configuration file. Their IDs are assigned as `CUSTOM-001` and up unless set explicitly.
- Rule plugins, loaded from the `plugins` configuration key or from the `promptlint.rules` entry point group.
- Baselines: `--baseline-create FILE` records current findings and `--baseline FILE` suppresses them. Fingerprints do not depend on line numbers.
- Quality score from 0 to 100 per file and in total, shown with `--score`. `--min-score N` fails the run when the total is below N.
- HTML report with `-f html`. The report is a single self-contained file.
- Prompt extraction from source files with source maps back to the original positions: Python (`.py`, `.pyi`), YAML (`.yaml`, `.yml`), JSON (OpenAI chat format), Markdown with frontmatter, Jupyter notebooks (`.ipynb`), and JavaScript or TypeScript (`.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs`).
- `--watch` re-lints when files change. `--jobs N` lints in parallel. Results are cached in `.promptlintcache` by content hash; `--no-cache` turns the cache off.
- `--quiet`, `-o/--output FILE`, `--no-color`, `--stdin-filename`, `--tokenizer {auto,tiktoken,heuristic}`, and `--version`.
- `promptlint init`, which writes a `.promptlintrc.json` that extends `promptlint:recommended`.
- `promptlint lsp` (also `python -m promptlint.lsp`): a zero-dependency language server with diagnostics, quick fixes, and rule hover. A VS Code extension skeleton is in `editors/vscode/`.
- Optional extras: `promptlint[yaml]` (PyYAML for the YAML extractor) and `promptlint[tiktoken]` (exact token counts). `promptlint[all]` installs both.
- Documentation: `docs/extractors.md`, `docs/plugins.md`, `docs/ci.md`, `docs/configuration.md`, and `docs/editor.md`.

### Changed

- `lint_paths()` accepts `jobs`, `use_cache`, and `cache_path` keyword arguments. Existing calls keep working.
- `Diagnostic` has an optional `fix` attribute. It defaults to `None`.
- The `--format` choices are `stylish`, `json`, `sarif`, `github`, and `html`.
- The GitHub Action has two new inputs: `min-score`, and `sarif-file`, which writes the SARIF report to a file.
- Directory scans still cover text prompts, Markdown, YAML, and JSON only. Source files are linted when they are named on the command line or matched by `include`.
- The `pyproject.toml` configuration needs Python 3.11 or later, because it uses `tomllib`. The package itself supports Python 3.9 and later.

## [0.1.0] - 2026-12-17

### Added

- Core models (`Severity`, `Diagnostic`, `Prompt`), the linter entry points `lint_text()` and `lint_paths()`, and the rule registry.
- Ten rules, PL001 through PL010: `vague-quantifier`, `conflicting-instructions`, `missing-output-format`, `unsafe-interpolation`, `negative-only-instruction`, `token-budget`, `duplicate-instruction`, `shouting`, `unclosed-tag`, and `undefined-placeholder`.
- Configuration through `.promptlintrc.json` or `[tool.promptlint]` in `pyproject.toml`, including per-rule severity and options.
- Inline disable comments: `promptlint-disable-next-line` and `promptlint-disable`.
- Output formats: `stylish`, `json`, `sarif` (SARIF 2.1.0), and `github` annotations.
- Command-line interface with `--format`, `--config`, `--max-warnings`, `--list-rules`, `--explain`, `--stdin`, and `--tokens`.
- Composite GitHub Action, pre-commit hook definition, and CI workflow covering Linux, Windows, and macOS on Python 3.9 through 3.13.

[Unreleased]: https://github.com/atg06/promptlint/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/atg06/promptlint/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/atg06/promptlint/releases/tag/v0.1.0
