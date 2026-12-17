# Contributing to promptlint

Thanks for your interest in promptlint. This guide covers local setup, the test workflow, and how to add a new rule, including a rule that offers an autofix.

## Development setup

promptlint has no runtime dependencies. Development needs only pytest:

```sh
git clone https://github.com/atg06/promptlint.git
cd promptlint
python -m pip install -e . pytest
pytest -q
```

Run the linter against the bundled examples to see every rule in action:

```sh
promptlint examples/
```

Supported Python versions are 3.9 through 3.13. Please avoid language features newer than 3.9. The `pyproject.toml` configuration path needs Python 3.11 or later, because it uses `tomllib`; keep that code path guarded.

## Project layout

```text
promptlint/
  models.py          Severity, TextEdit, Fix, Diagnostic, Prompt, FileResult
  tokens.py          Token estimation (heuristic, optional tiktoken)
  rules/             One module per rule, plus the registry in rules/__init__.py
  config.py          Configuration loading, extends, per-rule settings
  presets.py         promptlint:recommended, promptlint:strict, promptlint:all
  plugins.py         Custom regex rules and rule plugins
  linter.py          lint_text(), lint_paths(), source maps for extracted prompts
  extract/           Prompt extractors: Python, YAML, JSON, Markdown, ipynb, JS/TS
  fixer.py           apply_fixes(): applies Fix objects without overlaps
  baseline.py        Baseline fingerprints and suppression
  score.py           Quality score (0-100)
  cache.py           .promptlintcache content-hash cache
  directives.py      promptlint-disable comments
  formatters/        stylish, json, sarif, github, html
  lsp/               Zero-dependency language server
  cli.py             Command-line interface, init and lsp subcommands
tests/               Test suite (one file per area; tests carry OZ-/PL ids in their names)
examples/            Sample prompts used in CI
docs/                Rule reference (rules.md), configuration, extractors, plugins, CI, editors
editors/vscode/      VS Code extension skeleton
```

## Adding a new rule

1. **Pick an ID.** Rule IDs are sequential (`PL021`, `PL022`, ...). Check `promptlint --list-rules` and open issues first so IDs are not reused. Discuss the rule in an issue before large changes. The [new rule template](.github/ISSUE_TEMPLATE/new_rule.yml) covers what we need.

2. **Create the rule module.** Add `promptlint/rules/<rule_name>.py` with a subclass of `promptlint.rules.base.Rule` that defines:

   - `id`: the rule ID, for example `"PL021"`
   - `name`: the kebab-case name, for example `"my-new-rule"`
   - `description`: a single sentence, shown by `--list-rules`
   - `default_severity`: a `Severity` value
   - `rationale`, `bad`, and `good`: the text shown by `--explain`
   - `options`: optional mapping of option name to `(default, documentation)`
   - `check(prompt, options) -> list[Diagnostic]`: returns zero or more diagnostics

   Create diagnostics with `self.make(prompt, start, end, message, fix_hint=None, fix=None)`. Offsets are character offsets into `prompt.text`.

   Keep `check` pure and offline. Do not add dependencies.

3. **Add an autofix (optional).** Pass a `Fix` to `make()`. A `Fix` holds a list of `TextEdit(start_offset, end_offset, replacement)` objects, and all offsets refer to the original `prompt.text`:

   ```python
   from promptlint.models import Fix, TextEdit

   fix = Fix([TextEdit(m.start(), m.end(), "")], "Remove filler")
   out.append(self.make(prompt, m.start(), m.end(), "Filler phrase.", fix=fix))
   ```

   Rules: keep each fix to the minimal span, make it correct on its own, and never produce overlapping edits in one fix. `apply_fixes()` skips a fix that overlaps an accepted one. For files that are extracted from source code (`.py`, `.yaml`, `.json`, and so on), a replacement is spliced only when it contains safe characters (letters, digits, spaces, and `.,;!?()-/`), so avoid quotes, backslashes, braces, and angle brackets in replacements that should work on extracted prompts. Add a test that `apply_fixes()` produces the expected text and that a second pass does not change it again.

4. **Register the rule.** Add the class to `ALL_RULES` in `promptlint/rules/__init__.py`. `get_rule(id)` must find it. If the rule is purely stylistic, add its ID to `_STYLE_ONLY` in `promptlint/presets.py` so that `promptlint:recommended` turns it off.

5. **Write tests.** Add `tests/test_<rule_name>.py`. Every rule needs at least two positive tests (the rule fires) and one negative test (the rule stays quiet). Put the rule ID in test names or docstrings, for example `test_PL021_flags_...`. For a fix, also test the fixed output.

6. **Document it.** Add a section to `docs/rules.md` with the rule ID, name, default severity, a description, a bad example, and a good example. Add a row to the rule table in `README.md`, including whether the rule has an autofix. `promptlint --explain` reads from the same fields, so keep them consistent.

7. **Update the changelog.** Add an entry under `## [Unreleased]` in `CHANGELOG.md`.

8. **Run the checks.**

   ```sh
   pytest -q
   promptlint examples/ --format github
   promptlint examples/vague-and-conflicting.txt --fix-dry-run --no-color
   ```

## Pull requests

- Keep each pull request focused on one change.
- Fill in the [pull request template](.github/PULL_REQUEST_TEMPLATE.md).
- Make sure CI passes on every supported platform and Python version.
- Do not include real customer prompts or secrets in test fixtures or examples.

## Reporting bugs and requesting features

Use the issue templates. For bugs, include a minimal prompt file, the exact command, and the actual and expected output.

## Code of conduct

Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
