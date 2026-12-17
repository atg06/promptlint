# promptlint

**ESLint for LLM prompts: catch vague, conflicting, and fragile instructions before a model ever sees them.**

[![CI](https://github.com/atg06/promptlint/actions/workflows/ci.yml/badge.svg)](https://github.com/atg06/promptlint/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Python versions](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org/)

promptlint is a zero-dependency, offline linter for prompts. It reads plain text, Markdown, Jinja-style templates, and prompts embedded in Python, TypeScript, JavaScript, JSON, YAML, and Jupyter notebooks. It reports the patterns that make LLM behaviour unpredictable: vague quantifiers, contradictory instructions, unsafe template interpolation, leaked secrets, personal data, and token bloat. It fixes some of them automatically.

## Why

Prompts are code, but they are rarely reviewed like code.

- Words like "a few" or "etc." leave the model to guess what you meant.
- "Be concise" and "be thorough" in the same prompt get resolved unpredictably.
- Unwrapped template variables placed after your instructions are a common prompt-injection path.
- Leftover `TODO` markers, `[INSERT ...]` placeholders, and hard-coded API keys reach production unnoticed.

promptlint catches these before merge, in CI, on every commit, in your editor, and from the command line, with no network access and no runtime dependencies.

## Quick start

```sh
pipx install promptlint
promptlint prompts/
```

Plain `pip install promptlint` works as well. Python 3.9 or later is required.

Example output (abridged, from `python -m promptlint examples/vague-and-conflicting.txt --no-color`):

```text
examples/vague-and-conflicting.txt
  1:38  warning  Vague quantifier "some"; give an exact number or criterion.  PL001
            hint: Replace with a concrete count, range or selection rule.
  1:53  warning  Vague quantifier "a few"; give an exact number or criterion.  PL001
            hint: Replace with a concrete count, range or selection rule.
  2:13  error    Conflicting length (concise vs detailed): "Provide a detailed, thorough explanation" contradicts "Be concise" (line 2).  PL002
            hint: Keep only one of the two instructions or state when each applies.
  ...
  5:18  error    Conflicting format (JSON vs plain text): "Respond in plain text" contradicts "Respond in JSON" (line 5).  PL002
            hint: Keep only one of the two instructions or state when each applies.

x 7 problems (3 errors, 3 warnings, 1 info)
```

## Rules

Twenty rules ship with 1.0.0. Run `promptlint --list-rules` to see them with your installed version, and `promptlint --explain PL001` for the rationale and examples of one rule. A rule marked ✓ in the Autofix column can be fixed with `--fix`.

| ID | Name | Default severity | Autofix | What it flags |
| --- | --- | --- | :---: | --- |
| PL001 | `vague-quantifier` | warning | | Vague quantities such as "some", "a few", "several", "etc.", and "as needed" |
| PL002 | `conflicting-instructions` | error | | Contradictory length, list, or output-format instructions, such as "be concise" with "be detailed" |
| PL003 | `missing-output-format` | info | | Prompts of 40 words or more that never say what shape the answer should take |
| PL004 | `unsafe-interpolation` | warning | ✓ | Template variables that follow instructions but are not wrapped in delimiters; the fix wraps them in `<data>` tags |
| PL005 | `negative-only-instruction` | info | | "Don't", "never", or "do not" instructions with no positive alternative |
| PL006 | `token-budget` | warning | | Estimated token count above the budget (`max_tokens`, default 4000) |
| PL007 | `duplicate-instruction` | warning | ✓ | Near-identical sentences repeated within a prompt; the fix removes the repeat |
| PL008 | `shouting` | info | ✓ | Excessive ALL-CAPS words, runs of `!!!`, or repeated `IMPORTANT`; the fix lowercases or collapses them |
| PL009 | `unclosed-tag` | error | | Unbalanced XML-style tags or unclosed code fences |
| PL010 | `undefined-placeholder` | error | | Leftover `TODO`, `TBD`, `XXX`, `FIXME`, `[INSERT ...]`, or `<placeholder>` text |
| PL011 | `relative-time` | info | | "today", "currently", "latest", "this year", or "recently" when the prompt provides no date |
| PL012 | `ambiguous-reference` | info | | A sentence that opens with "it", "this", "that", or "they" when nothing before it names the antecedent |
| PL013 | `long-sentence` | info | | Sentences longer than 40 words (option `max_words`) |
| PL014 | `role-confusion` | warning | | Several conflicting personas ("You are a X" ... "You are a Y") |
| PL015 | `inconsistent-examples` | warning | | Few-shot examples (`Input:`/`Output:`, `Q:`/`A:`, `<example>`) with mismatched structure or label counts |
| PL016 | `secret-in-prompt` | error | | Hard-coded API keys and tokens (`sk-`, `ghp_`, `AKIA`, `xox`, private key blocks), including inside code blocks |
| PL017 | `pii-in-prompt` | warning | | Literal e-mail addresses, phone numbers, IBANs, and Luhn-valid card numbers |
| PL018 | `template-var-mismatch` | warning | | One variable written in mixed syntaxes (`{x}` and `{{x}}`) or near-duplicate names such as `user_name` and `username` |
| PL019 | `politeness-filler` | info | ✓ | Filler such as "please kindly", "if you could", and "I would like you to" |
| PL020 | `instruction-after-data` | info | | The only instruction comes after a data or variable block that is more than 60% of the prompt |

Rules PL001, PL005, PL011, and PL019 also recognise Turkish, German, Spanish, and French through the `languages` option. Set `languages` to a subset of `en`, `tr`, `de`, `es`, `fr` to narrow it.

## Lints prompts inside your code

Directory scans read `.txt`, `.md`, `.prompt`, `.j2`, `.jinja`, `.jinja2`, `.yaml`, `.yml`, and `.json` files. Other source files are linted when you name them on the command line, or when a directory scan matches them through `include`:

- **Python** (`.py`, `.pyi`): string literals assigned to names that contain `prompt`, `instruction`, or `system`, and `{"role": ..., "content": ...}` chat messages. f-string fields become placeholders.
- **YAML** (`.yaml`, `.yml`) and **JSON** (`.json`): keys such as `prompt`, `system`, `instructions`, `template`, and `content` under a chat role, in the OpenAI chat format.
- **Markdown with YAML frontmatter** (`.md`): prompt-like frontmatter keys and the body. Markdown without frontmatter is plain text.
- **Jupyter notebooks** (`.ipynb`): markdown cells, and prompt strings in code cells.
- **JavaScript and TypeScript** (`.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs`): template literals and strings assigned to prompt-like names.

Findings point at the original file and line, not at the extracted text. Files that cannot be parsed fall back to plain-text linting. Extraction details are in [docs/extractors.md](docs/extractors.md).

To lint source files during a directory scan, add them to `include`. Because `include` limits the scan, list every pattern you want:

```json
{ "include": ["**/*.py", "**/*.ts", "prompts/**/*.md"] }
```

## Autofix

```sh
promptlint prompts/ --fix-dry-run   # show the changes as a diff, change nothing
promptlint prompts/ --fix           # apply the changes in place
```

Autofix covers PL004, PL007, PL008, and PL019. Fixes are applied in up to 10 passes, and each pass rechecks the file's structure. Fixes in plain text files are applied directly. In extracted files (Python, YAML, JSON, and so on), a fix is applied only when promptlint can map it back to the original characters safely. Other fixes are skipped and reported on stderr. CRLF line endings are preserved, and files that are not valid UTF-8 are skipped.

## Presets and inheritance

| Preset | What it enables |
| --- | --- |
| `promptlint:all` | Every rule at its default severity. This is the behaviour without a configuration file. |
| `promptlint:recommended` | Like `all`, but the purely stylistic rules PL008, PL013, and PL019 are off. |
| `promptlint:strict` | Every rule on, each severity raised one level (info to warning, warning to error). |

```json
{
  "extends": ["promptlint:recommended", "./team-base.json"],
  "max_tokens": 3000,
  "include": ["prompts/**/*"],
  "exclude": ["prompts/legacy/**"],
  "rules": {
    "PL003": "off",
    "PL001": "error",
    "PL006": ["warning", { "max_tokens": 2000 }]
  }
}
```

Later entries in `extends` override earlier ones, and the file itself overrides everything it extends. Chains deeper than 10 levels and circular chains are configuration errors. A `pyproject.toml` `[tool.promptlint]` table accepts the same keys. The full list is in [docs/configuration.md](docs/configuration.md).

## Custom rules

Add regular-expression rules without writing Python:

```json
{
  "custom_rules": [
    {
      "id": "ACME-SECRET",
      "pattern": "internal-only-\\w+",
      "message": "Internal identifier {match} must not appear in prompts.",
      "severity": "error",
      "flags": "i"
    }
  ]
}
```

`id` is optional; without it the rule is named `CUSTOM-001`, `CUSTOM-002`, and so on. Custom IDs cannot reuse a built-in rule ID. `flags` accepts `i`, `m`, `s`, and `x`.

## Plugins

A plugin is a Python module that provides rules. List module names in `plugins`, or publish the module as a package with the `promptlint.rules` entry point group. Plugins run arbitrary code, so enable only the ones you trust. A complete example, with autofix and the entry point definition, is in [docs/plugins.md](docs/plugins.md).

## Baseline

Adopt promptlint in an existing project without fixing everything first:

```sh
promptlint prompts/ --baseline-create .promptlint-baseline.json   # record current findings, exit 0
promptlint prompts/ --baseline .promptlint-baseline.json          # report only new findings
```

Fingerprints use the rule, the normalised path, the whitespace-normalised line text, and the occurrence number, not the line number. Editing unrelated lines does not reintroduce old findings. A missing or broken baseline file is a usage error (exit 2).

## Quality score

`--score` prints a 0 to 100 score for each file and for the total. Findings are weighted (error 10, warning 3, info 1) and normalised by token count, so a long, mostly clean prompt scores higher than a short prompt with the same finding. A file with any finding scores at most 99.

```sh
promptlint prompts/ --score
promptlint prompts/ --min-score 80   # exit 1 when the total score is below 80
```

## Output formats

Select a format with `-f` or `--format`:

| Format | Use it for |
| --- | --- |
| `stylish` (default) | Coloured terminal output for humans. Respects `NO_COLOR` and `--no-color`. |
| `json` | Scripts and custom tooling. Includes the score when `--score` is set. |
| `sarif` | SARIF 2.1.0 for GitHub code scanning. |
| `github` | Workflow annotation commands (`::error` and `::warning`) shown inline on pull requests. |
| `html` | A single self-contained HTML report with a dark and a light theme, written with `-o report.html`. It loads no external resources. |

```sh
promptlint prompts/ -f html -o report.html
```

## Watch, parallel runs, and cache

- `--watch` re-lints when files change. Stop it with Ctrl+C.
- `--jobs N` lints in N processes. `--jobs 0` uses all CPUs.
- Results are cached in `.promptlintcache`, keyed by file content and configuration. Use `--no-cache` to skip the cache.
- `--quiet` shows errors only. `-o FILE` writes the report to a file.

## Editor support

promptlint includes a zero-dependency language server that speaks LSP over stdio. It publishes diagnostics on open, change, and save, offers quick fixes for diagnostics that have one, and shows the rule explanation on hover.

```sh
promptlint lsp            # or: python -m promptlint.lsp
```

A VS Code extension skeleton lives in `editors/vscode/`. Setup for VS Code and other editors is in [docs/editor.md](docs/editor.md).

## Inline disables

Silence a rule for the next line, or for the rest of the file, with a comment in the syntax your file already uses:

```markdown
<!-- promptlint-disable-next-line PL001 -->
Summarize the report in a few sentences.

<!-- promptlint-disable PL005 -->
Never mention competitors.
```

```python
# promptlint-disable-next-line PL010
TEMPLATE = "Describe the product: [INSERT PRODUCT HERE]"
```

```jinja
{# promptlint-disable-next-line PL004 #}
Answer about {{ user_question }}.
```

A `promptlint-disable` comment with no rule ID silences all rules, and `promptlint-enable` ends the range.

## GitHub Action

The repository ships a composite action that installs promptlint from PyPI and lints your prompts. Check out your code first:

```yaml
name: Lint prompts
on: [pull_request]

jobs:
  promptlint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: atg06/promptlint@v1
        with:
          paths: prompts/
          format: github
          max-warnings: "10"
          min-score: "80"
```

| Input | Default | Description |
| --- | --- | --- |
| `paths` | `.` | Space-separated files or directories to lint |
| `format` | `github` | One of `stylish`, `json`, `sarif`, `github`, `html` |
| `version` | latest | promptlint version to install from PyPI |
| `max-warnings` | none | Fail when the number of warnings exceeds this value |
| `min-score` | none | Fail when the total quality score is below this value |
| `sarif-file` | none | Write a SARIF 2.1.0 report to this file and upload it with `github/codeql-action/upload-sarif` |

A complete SARIF upload workflow, a pre-commit setup, and a migration path for an existing repository are in [docs/ci.md](docs/ci.md).

## pre-commit

```yaml
repos:
  - repo: https://github.com/atg06/promptlint
    rev: v1.0.0
    hooks:
      - id: promptlint
```

The hook runs on `.txt`, `.md`, `.prompt`, `.j2`, and `.jinja` files. To lint source files too, override `files` in your own configuration; see [docs/ci.md](docs/ci.md).

## Command-line reference

```text
promptlint [paths...] [options]
promptlint init        # write .promptlintrc.json
promptlint lsp         # start the language server
```

| Flag | Description |
| --- | --- |
| `-f`, `--format {github,html,json,sarif,stylish}` | Output format (default: `stylish`) |
| `-o`, `--output FILE` | Write the report to FILE instead of stdout |
| `-c`, `--config CONFIG` | Use this configuration file instead of searching for one |
| `--max-warnings N` | Exit 1 when there are more than N warnings |
| `--quiet` | Report errors only (hide warnings and info) |
| `--list-rules` | List all rules and exit |
| `--explain RULE` | Explain one rule by ID or name, such as `PL001`, and exit |
| `--stdin` | Read the prompt from standard input |
| `--stdin-filename STDIN_FILENAME` | Name to report for stdin input |
| `--tokens` | Show estimated token counts |
| `--tokenizer {auto,tiktoken,heuristic}` | Token counter: `heuristic` (default), `tiktoken` (exact, needs the package), or `auto` |
| `--jobs N` | Lint files in N parallel processes (`0` = all CPUs) |
| `--no-cache` | Do not read or write `.promptlintcache` |
| `--no-color` | Disable coloured output |
| `--watch` | Re-lint whenever files change (Ctrl+C to stop) |
| `--version` | Show the version and exit |
| `--fix` | Apply automatic fixes to the files in place |
| `--fix-dry-run` | Show the fixes as a diff, change nothing |
| `--baseline-create FILE` | Write all current findings to FILE and exit 0 |
| `--baseline FILE` | Ignore findings recorded in the baseline FILE |
| `--score` | Show the 0 to 100 quality score, per file and total |
| `--min-score N` | Exit 1 when the total quality score is below N |

Exit codes: `0` when no errors were found, `1` when errors were found, `--max-warnings` was exceeded, or `--min-score` was not reached, and `2` for usage and configuration errors.

## Configuration

promptlint uses `-c`/`--config` when given. Otherwise it searches the current directory and its parents for `.promptlintrc.json`, and for a `[tool.promptlint]` table in `pyproject.toml`. Each rule accepts `"off"`, `"info"`, `"warning"`, or `"error"`, or a two-item array of severity and an options object. The keys, the discovery order, and the rule options are described in [docs/configuration.md](docs/configuration.md).

`pyproject.toml` configuration requires Python 3.11 or later, because it uses the standard-library `tomllib` module. On older versions promptlint reads `.promptlintrc.json` only.

## Programmatic API

```python
from promptlint import lint_paths, lint_text, load_config
from promptlint.fixer import apply_fixes

text = "Please kindly summarize a few points."
diagnostics = lint_text(text, path="prompt.txt")
for d in diagnostics:
    print(d.rule_id, d.line, d.column, d.message)

fixed, applied = apply_fixes(text, diagnostics)  # ("Summarize a few points.", 1)

results = lint_paths(["prompts/"], load_config(), jobs=0, use_cache=True)
for r in results:
    print(r.path, len(r.diagnostics), r.tokens)
```

- `lint_text(text, path="<stdin>", config=None)` returns a list of `Diagnostic` objects. Each has `rule_id`, `message`, `severity`, `line`, `column`, `end_line`, `end_column`, `fix_hint`, and `fix`.
- `lint_paths(paths, config=None, jobs=1, use_cache=False, cache_path=None)` returns a list of `FileResult` objects with `path`, `diagnostics`, and `tokens`.
- `load_config(explicit=None, start=None)` returns a `Config`, using the same discovery as the command line.
- `apply_fixes(text, diagnostics)` returns `(new_text, applied_count)`. It lives in `promptlint.fixer`.

## Documentation

| Document | Contents |
| --- | --- |
| [docs/rules.md](docs/rules.md) | Every rule with bad and good examples |
| [docs/configuration.md](docs/configuration.md) | All configuration keys, discovery, presets, and rule options |
| [docs/extractors.md](docs/extractors.md) | Which prompts are extracted from which files |
| [docs/plugins.md](docs/plugins.md) | Writing custom rules and rule plugins |
| [docs/ci.md](docs/ci.md) | GitHub Action, SARIF upload, pre-commit, and baselines |
| [docs/editor.md](docs/editor.md) | Language server and VS Code |

## Contributing

Bug reports, rule proposals, and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a security issue, see [SECURITY.md](SECURITY.md).

## License

promptlint is released under the [Apache License 2.0](LICENSE).
