"""apply_fixes + end-to-end autofix behaviour (OZ-027)."""
from __future__ import annotations

from conftest import run

from promptlint import lint_text
from promptlint.fixer import apply_fixes
from promptlint.models import Diagnostic, Fix, Severity, TextEdit


def _diag(*edits, rule="PLX"):
    return Diagnostic(rule, "m", Severity.INFO, 1, 1, 1, 2, None, Fix(list(edits)))


def _fix_all(text):
    return apply_fixes(text, lint_text(text, "t.txt"))


def test_oz027_apply_fixes_basic_and_offsets_refer_to_original():
    d1 = _diag(TextEdit(0, 1, "AB"))
    d2 = _diag(TextEdit(5, 6, "Z"))
    assert apply_fixes("a bc d e", [d2, d1]) == ("AB bc Z e", 2)


def test_oz027_apply_fixes_skips_overlapping_edits():
    text = "0123456789"
    new, n = apply_fixes(text, [_diag(TextEdit(2, 6, "X")), _diag(TextEdit(4, 8, "Y")), _diag(TextEdit(8, 10, "Z"))])
    assert (new, n) == ("01X67Z", 2)


def test_oz027_apply_fixes_fix_is_atomic():
    text = "abcdefghij"
    first = _diag(TextEdit(0, 3, ""))
    second = _diag(TextEdit(5, 6, "!"), TextEdit(2, 4, "?"))  # second edit overlaps the first fix
    new, n = apply_fixes(text, [first, second])
    assert (new, n) == ("defghij", 1)


def test_oz027_apply_fixes_ignores_invalid_and_missing_fixes():
    plain = Diagnostic("PLX", "m", Severity.INFO, 1, 1, 1, 2)
    bad = _diag(TextEdit(5, 99, "x"))
    inverted = _diag(TextEdit(3, 1, "x"))
    empty = Diagnostic("PLX", "m", Severity.INFO, 1, 1, 1, 2, None, Fix([]))
    assert apply_fixes("abc", [plain, bad, inverted, empty]) == ("abc", 0)


def test_oz027_apply_fixes_inserts_and_same_point_conflict():
    new, n = apply_fixes("abc", [_diag(TextEdit(1, 1, "X")), _diag(TextEdit(1, 1, "Y")), _diag(TextEdit(3, 3, "!"))])
    assert (new, n) == ("aXbc!", 2)


def test_oz027_apply_fixes_empty_input_and_accepts_plain_list_fix():
    assert apply_fixes("abc", []) == ("abc", 0)
    d = Diagnostic("PLX", "m", Severity.INFO, 1, 1, 1, 2)
    d.fix = [TextEdit(0, 1, "z")]  # a bare list of edits is tolerated
    assert apply_fixes("abc", [d]) == ("zbc", 1)


def test_oz027_end_to_end_pl019_removes_filler_and_capitalizes():
    assert _fix_all("I would like you to summarize the text.") == ("Summarize the text.", 1)
    assert _fix_all("Can you please kindly summarize the text.")[0] == "Can you summarize the text."


def test_oz027_end_to_end_pl008_collapses_and_lowercases():
    new, n = _fix_all("Be careful!!! NEVER share the PASSWORD or SECRET or TOKEN.")
    assert new == "Be careful! Never share the password or secret or token." and n == 2
    assert lint_text(new, "t.txt") == [] or all(d.rule_id != "PL008" for d in lint_text(new, "t.txt"))


def test_oz027_end_to_end_pl007_removes_duplicate_sentence():
    new, n = _fix_all("Answer in French please now.\nBe brief.\nAnswer in French please now.\n")
    assert new == "Answer in French please now.\nBe brief.\n" and n == 1
    inline, _ = apply_fixes("Answer in French please now. Be brief. Answer in French please now.",
                            run("Answer in French please now. Be brief. Answer in French please now.", "PL007"))
    assert inline == "Answer in French please now. Be brief."


def test_oz027_end_to_end_pl004_wraps_and_is_idempotent():
    new, n = _fix_all("Summarize the following text: {{user_text}}")
    assert new == "Summarize the following text: <data>{{user_text}}</data>" and n == 1
    assert run(new, "PL004") == []
    assert _fix_all(new)[1] == 0


def test_oz027_fixes_are_stable_after_second_pass():
    text = "Please kindly translate this!!! IMPORTANT IMPORTANT IMPORTANT IMPORTANT. Translate a thing now.\n"
    once, _ = _fix_all(text)
    twice, n = _fix_all(once)
    assert twice == once and n == 0
