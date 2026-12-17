"""OZ-001: models, tokens, registry, linter basics."""
from __future__ import annotations

from promptlint import Prompt, Severity, lint_text
from promptlint.rules import ALL_RULES, get_rule
from promptlint.tokens import estimate_tokens


def test_oz001_registry_has_twenty_unique_rules():
    ids = [r.id for r in ALL_RULES]
    assert ids == ["PL%03d" % i for i in range(1, 21)]
    assert len({r.name for r in ALL_RULES}) == 20


def test_oz001_get_rule_by_id_and_name():
    assert get_rule("pl004").name == "unsafe-interpolation"
    assert get_rule("shouting").id == "PL008"
    assert get_rule("nope") is None


def test_oz001_prompt_position_is_one_based():
    p = Prompt.from_text("ab\ncde\n\nf")
    assert p.position(0) == (1, 1)
    assert p.position(4) == (2, 2)
    assert p.position(len(p.text)) == (4, 2)
    assert p.lines == ["ab", "cde", "", "f"]


def test_oz001_severity_parse():
    assert Severity.parse("WARN") is Severity.WARNING
    assert Severity.parse("error") is Severity.ERROR


def test_oz001_estimate_tokens_monotonic():
    assert estimate_tokens("") == 0
    assert 0 < estimate_tokens("hello world") < estimate_tokens("hello world " * 50)


def test_oz001_lint_text_sorted_and_clean_text_is_empty():
    assert lint_text("Short and sweet.") == []
    d = lint_text("TODO\nSome things.")
    assert [x.line for x in d] == sorted(x.line for x in d)


def test_oz001_diagnostic_fields_complete():
    d = lint_text("Give some examples.")[0]
    assert (d.line, d.column, d.end_line, d.end_column) == (1, 6, 1, 10)
    assert d.fix_hint and d.severity is Severity.WARNING
