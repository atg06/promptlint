# Continuous integration

promptlint runs in CI in three ways: the GitHub Action, pre-commit, or a plain command in any pipeline. This page covers each one, a SARIF upload to GitHub code scanning, and how to adopt promptlint in a repository that already has findings.

## GitHub Action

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

The action installs promptlint from PyPI, then runs it on `paths`. The default `format` of `github` writes workflow annotations, so findings appear inline on the pull request. The step fails when there are errors, when there are more warnings than `max-warnings`, or when the total score is below `min-score`.

Pin `version` to a release if you need reproducible results across runs. Leave it empty to use the latest release.

## SARIF upload to code scanning

Set `sarif-file` to write a SARIF 2.1.0 report and upload it with the CodeQL action. The report is written even when the lint step fails, so the upload step should run with `if: always()`:

```yaml
name: promptlint
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read
  security-events: write

jobs:
  promptlint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Lint prompts
        uses: atg06/promptlint@v1
        with:
          paths: prompts/
          sarif-file: promptlint.sarif
          min-score: "70"

      - name: Upload SARIF to code scanning
        if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: promptlint.sarif
```

When `sarif-file` is set, the action writes SARIF instead of the `format` output, so inline annotations are not produced in that job. To get both, add a second step that runs `promptlint` with `--format github`.

The `security-events: write` permission is required for the upload. Use `--format sarif` on the command line if you run promptlint directly.

## Running the command directly

Any CI system can run the command. Install from PyPI, then run:

```sh
pip install promptlint
promptlint prompts/ --format github --max-warnings 10 --min-score 80
```

Exit codes: `0` when the run passes, `1` when errors were found, the warning limit was exceeded, or the score is below the gate, and `2` for usage and configuration errors. Keep `2` in mind when you read a failing job's log.

Cache the `.promptlintcache` file between runs to skip unchanged files. Use `--no-cache` if you do not want a cache.

## Adopting promptlint in an existing repository

A repository that already has findings can adopt promptlint without fixing everything first. Record the current findings once, then fail only on findings that are not in the baseline:

```sh
promptlint prompts/ --baseline-create .promptlint-baseline.json
git add .promptlint-baseline.json
git commit -m "Record promptlint baseline"
```

Then lint against the baseline in CI. The action has no baseline input, so use a `run` step:

```yaml
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install promptlint
      - run: promptlint prompts/ --baseline .promptlint-baseline.json --format github
```

Baseline fingerprints ignore line numbers. Moving or reformatting an old finding does not make it new. Fixing it removes it from the baseline on the next `--baseline-create`. A missing or unreadable baseline file exits with code 2, so a deleted baseline breaks the build instead of passing silently.

To shrink the baseline over time, run `--baseline-create` again after fixing findings.

## pre-commit

```yaml
repos:
  - repo: https://github.com/atg06/promptlint
    rev: v1.0.0
    hooks:
      - id: promptlint
```

The hook runs on `.txt`, `.md`, `.prompt`, `.j2`, and `.jinja` files. To lint prompts embedded in code, override `files` in your configuration. pre-commit passes the matching files to promptlint, and an explicitly named file is always extracted:

```yaml
repos:
  - repo: https://github.com/atg06/promptlint
    rev: v1.0.0
    hooks:
      - id: promptlint
        files: '\.(txt|md|prompt|j2|jinja|ya?ml|json|py|ts|js|ipynb)$'
```

Use a release tag for `rev`. Run `pre-commit autoupdate` to move to a newer one.

## Autofix in CI

Do not run `--fix` in CI. Run `--fix-dry-run` to show the changes that would be made, and fix them locally with `--fix`:

```sh
promptlint prompts/ --fix-dry-run --no-color
```

## Choosing a format

| Format | Where it is read |
| --- | --- |
| `github` | Workflow annotations on the pull request |
| `sarif` | GitHub code scanning, through `upload-sarif` |
| `json` | Your own scripts, dashboards, or a quality gate |
| `html` | A file you attach to the build artifacts, written with `-o` |

```yaml
      - run: promptlint prompts/ -f html -o promptlint-report.html
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: promptlint-report
          path: promptlint-report.html
```

The HTML report is self-contained, so it can be opened from the artifact without network access.
