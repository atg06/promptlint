# Configuration

promptlint reads its configuration from a JSON file, `.promptlintrc.json`, or from a `[tool.promptlint]` table in `pyproject.toml`. Both accept the same keys.

## Where the configuration comes from

1. The file given with `-c PATH` / `--config PATH`. A `pyproject.toml` or other TOML file is read as TOML.
2. Otherwise, promptlint starts in the current directory and walks up through its parents. In each directory it checks for `.promptlintrc.json` first, then for `pyproject.toml` with a `[tool.promptlint]` table.
3. If nothing is found, the defaults apply: every rule on at its default severity, and `max_tokens` of 4000.

`promptlint init` writes a starter `.promptlintrc.json` that extends `promptlint:recommended`. It never overwrites an existing file.

Configuration errors, such as an unknown key or an unknown rule ID, stop the run with exit code 2 and name the key.

## Keys

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `extends` | string or list of strings | `[]` | Presets (`promptlint:recommended`, `promptlint:strict`, `promptlint:all`) or paths to other configuration files, relative to this file. |
| `rules` | object | `{}` | Per-rule settings. Keys are rule IDs (`PL001`) or rule names (`vague-quantifier`). |
| `include` | list of glob patterns | `[]` | When set, a directory scan lints only the matching files. It also enables source files that are matched, such as `**/*.py`. |
| `exclude` | list of glob patterns | `[]` | Files and directories to skip. |
| `max_tokens` | positive integer | `4000` | Token budget used by PL006. |
| `custom_rules` | list of objects | `[]` | Regular-expression rules. See below. |
| `plugins` | list of module names | `[]` | Python modules that provide rules. See [plugins.md](plugins.md). |

Unknown keys are errors. The tokenizer is a command-line option (`--tokenizer`), not a configuration key.

### Rule settings

Each entry in `rules` takes one of these forms:

```json
{
  "rules": {
    "PL003": "off",
    "PL001": "error",
    "PL006": ["warning", { "max_tokens": 2000 }],
    "PL013": ["info", { "max_words": 30 }]
  }
}
```

- `"off"` disables the rule.
- `"info"`, `"warning"`, or `"error"` enables it at that severity.
- `[severity, options]` does both and passes options to the rule.

### Rule options

| Rule | Option | Default | Meaning |
| --- | --- | --- | --- |
| PL001 `vague-quantifier` | `words` | built-in list | Vague phrases to flag. Replaces the default list. |
| PL001 | `extra_words` | `[]` | Phrases to flag in addition to `words`. |
| PL001, PL005, PL011, PL019 | `languages` | `en`, `tr`, `de`, `es`, `fr` | Languages whose words or negations are recognised. |
| PL003 `missing-output-format` | `min_words` | `40` | Prompts shorter than this are not checked. |
| PL004 `unsafe-interpolation` | `min_preceding_words` | `3` | Flag a variable only when at least this many instruction words come before it. |
| PL004 | `ignore` | `[]` | Variable names that are trusted and never flagged. |
| PL006 `token-budget` | `max_tokens` | `4000` | Same as the top-level `max_tokens`. The top-level key applies when this option is not set. |
| PL007 `duplicate-instruction` | `min_words` | `4` | Sentences shorter than this are ignored. |
| PL008 `shouting` | `max_caps_words` | `3` | ALL-CAPS words allowed before the rule fires. Acronyms are excluded. |
| PL008 | `max_important` | `3` | Occurrences of `IMPORTANT` allowed before the rule fires. |
| PL010 `undefined-placeholder` | `extra_patterns` | `[]` | Extra regular expressions that count as placeholders. |
| PL013 `long-sentence` | `max_words` | `40` | Sentences with more words than this are flagged. |
| PL017 `pii-in-prompt` | `ignore_emails` | `[]` | E-mail addresses or domains that may stay in the prompt. |
| PL020 `instruction-after-data` | `data_ratio` | `0.6` | Share of the prompt that must be data before the rule applies. |
| PL020 | `variable_weight` | `2000` | Assumed size, in characters, of a variable that stands alone on a line. |

`promptlint --explain RULE` lists the options of one rule.

## Presets

| Preset | Effect |
| --- | --- |
| `promptlint:all` | Every rule at its default severity. |
| `promptlint:recommended` | Like `all`, with PL008, PL013, and PL019 off. These are purely stylistic. |
| `promptlint:strict` | Every rule on, each severity raised one level. Errors stay errors. |

When several entries in `extends` set the same rule, the later entry wins. The file itself overrides everything it extends. Presets can be combined with a local file:

```json
{
  "extends": ["promptlint:strict", "./promptlint-base.json"],
  "rules": { "PL003": "off" }
}
```

## Custom rules

```json
{
  "custom_rules": [
    {
      "id": "ACME-SECRET",
      "pattern": "internal-only-\\w+",
      "message": "Internal identifier {match} must not appear in prompts.",
      "severity": "error",
      "flags": "i",
      "description": "Internal identifiers are not allowed in prompts."
    }
  ]
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `pattern` | yes | Python regular expression. Every non-empty match is a finding. |
| `id` | no | Rule ID. Defaults to `CUSTOM-001`, `CUSTOM-002`, and so on. It cannot reuse a built-in ID. |
| `message` | no | Finding text. `{match}` is replaced with the matched text, up to 80 characters. |
| `severity` | no | `info`, `warning` (default), or `error`. |
| `flags` | no | Any of `i` (ignore case), `m` (multi-line), `s` (dot matches newline), `x` (verbose). |
| `description` | no | Text shown by `--explain` and `--list-rules`. |

## pyproject.toml

```toml
[tool.promptlint]
extends = ["promptlint:recommended"]
max_tokens = 4000
exclude = ["vendor/**"]

[tool.promptlint.rules]
PL005 = "off"
PL001 = ["error", { words = ["some", "a few"] }]
```

Reading TOML requires Python 3.11 or later. On older versions, use `.promptlintrc.json`.

## Patterns

`include` and `exclude` use shell-style patterns (`*`, `?`, `[...]`). A pattern matches the path relative to the scan, the file name alone, or any path ending in the pattern. Example:

```json
{
  "include": ["prompts/**/*", "**/*.py"],
  "exclude": ["prompts/legacy/**", "**/test_*.py"]
}
```

## Directories skipped by default

Directory scans skip `.git`, `node_modules`, `__pycache__`, `.venv`, `venv`, `.tox`, and hidden directories. The configuration file `.promptlintrc.json` is never linted.
