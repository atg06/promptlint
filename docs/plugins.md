# Custom rules and plugins

promptlint has two ways to add rules beyond the built-in set:

1. **Custom regular-expression rules** in the configuration file, for simple patterns. No Python code is needed. See [configuration.md](configuration.md#custom-rules).
2. **Rule plugins**, which are Python modules that return rule objects. Use them for checks that need code, such as a team style guide or a lookup against your own vocabulary.

Plugins run arbitrary Python code with your permissions. Enable only plugins you trust.

## Example: a plugin module

This rule flags a self-reference that a team style guide forbids, and offers an autofix that removes it:

```python
# acme_rules.py
import re

from promptlint.models import Fix, Severity, TextEdit
from promptlint.rules.base import Rule


class ForbiddenPhrase(Rule):
    id = "ACME001"
    name = "forbidden-phrase"
    description = "Flags the phrase 'as an AI' in prompts."
    default_severity = Severity.WARNING
    rationale = "The team style guide forbids self-references in customer-facing prompts."
    bad = "As an AI, I will summarize the text."
    good = "Summarize the text."

    def check(self, prompt, options=None):
        out = []
        for m in re.finditer(r"as an ai,?\s*", prompt.text, re.IGNORECASE):
            out.append(self.make(
                prompt, m.start(), m.end(),
                "Remove the self-reference %r." % m.group(0).strip(),
                fix=Fix([TextEdit(m.start(), m.end(), "")], "Remove self-reference"),
            ))
        return out


RULES = [ForbiddenPhrase()]
```

Enable it from the configuration file. The module is imported from the directory that contains the configuration file, so `acme_rules.py` sits next to `.promptlintrc.json`:

```json
{
  "plugins": ["acme_rules"],
  "rules": { "ACME001": "error" }
}
```

Then check it:

```sh
promptlint --list-rules            # ACME001 is listed
promptlint prompts/ --fix-dry-run  # shows the autofix as a diff
promptlint --explain ACME001
```

## What a plugin module can provide

A plugin module must define one of these:

| Form | Example |
| --- | --- |
| A module-level `RULES` list of rule instances or rule classes | `RULES = [ForbiddenPhrase()]` |
| A `register(registry)` function that calls `registry.add(rule)` | `def register(registry): registry.add(ForbiddenPhrase())` |

A module that has neither is an error (exit code 2) when it is listed in `plugins`.

## The rule contract

A rule is a subclass of `promptlint.rules.base.Rule` (or any object with the same attributes) and provides:

| Attribute or method | Required | Notes |
| --- | --- | --- |
| `id` | yes | Letters, digits, `-`, and `_`. It must start with a letter, and it must not reuse a built-in or another plugin's ID. |
| `name` | recommended | Kebab-case name. Rules can be configured by name as well as by ID. |
| `description` | recommended | One sentence, shown by `--list-rules`. |
| `default_severity` | recommended | A `Severity` value. Defaults to `warning`. |
| `rationale`, `bad`, `good` | recommended | Text shown by `--explain`. |
| `options` | no | `{name: (default, documentation)}`. Options come from `rules` in the configuration. |
| `check(prompt, options)` | yes | Returns a list of `Diagnostic` objects. Keep it offline and free of side effects. |

`self.make(prompt, start, end, message, fix_hint=None, fix=None)` creates a diagnostic. `start` and `end` are character offsets in `prompt.text`, and promptlint converts them to lines and columns. `fix` takes a `Fix` built from `TextEdit(start, end, replacement)` objects. All offsets refer to the original text, and `apply_fixes()` drops a fix whose edits overlap another accepted fix.

Plugin rules are cached with the rest of the configuration, and the cache key includes the plugin's source, so editing a plugin invalidates cached results.

## Entry points

A package can publish rules without any configuration. In its `pyproject.toml`:

```toml
[project.entry-points."promptlint.rules"]
acme = "acme_rules:RULES"
```

An entry point may resolve to a list, to a single rule, or to a `register` callable. Installed packages' entry points are loaded on every run. A broken entry point produces a warning and does not stop the run. A rule whose ID is already in use is ignored with a warning.

## Errors

| Problem | Result |
| --- | --- |
| A listed plugin cannot be imported | Exit code 2, with the module name and the import error |
| A plugin has no `RULES` and no `register` | Exit code 2 |
| A custom rule ID clashes with a built-in rule | Exit code 2 |
| An entry point fails to load | Warning, the rest of the run continues |

## Testing a plugin rule

Test the rule directly, in the same way as the built-in rules:

```python
from promptlint.models import Prompt

from acme_rules import ForbiddenPhrase


def test_ACME001_flags_self_reference():
    found = ForbiddenPhrase().check(Prompt.from_text("As an AI, summarize the report."))
    assert [d.rule_id for d in found] == ["ACME001"]
```

For an end-to-end check, run the command-line tool on a fixture file, or call `lint_text(text, config=...)` with a `Config` whose `plugins` list names your module.
