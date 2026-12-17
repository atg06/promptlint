"""Rule tests for PL011-PL020 + multilingual vocab (OZ-016..OZ-026).

Every rule: >=2 positive, >=1 negative. Secrets/PII used here are obviously fake and are assembled at run time.
"""
from __future__ import annotations

from conftest import run

from promptlint import Config
from promptlint.config import RuleSetting


def _luhn_fix(prefix: str, length: int = 16) -> str:
    """Complete ``prefix`` with a Luhn check digit (for fake test cards)."""
    body = prefix + "0" * (length - len(prefix) - 1)
    for c in range(10):
        digits = [int(x) for x in body + str(c)]
        total = sum(d if i % 2 == 0 else (d * 2 - 9 if d * 2 > 9 else d * 2) for i, d in enumerate(reversed(digits)))
        if total % 10 == 0:
            return body + str(c)
    raise AssertionError


def _iban(country: str, bban: str) -> str:
    for check in range(2, 99):
        cand = "%s%02d%s" % (country, check, bban)
        moved = cand[4:] + cand[:4]
        if int("".join(str(int(ch, 36)) for ch in moved)) % 97 == 1:
            return cand
    raise AssertionError


# ---- OZ-016 PL011 relative-time ---------------------------------------------------------
def test_oz016_pl011_positive_today_and_latest():
    d = run("Summarize the latest news today.", "PL011")
    assert [(x.line, x.column) for x in d] == [(1, 15), (1, 27)]


def test_oz016_pl011_positive_phrases_case_insensitive():
    d = run("Tell me what is Recently popular. This Year matters.", "PL011")
    assert len(d) == 2 and d[0].severity.value == "info"


def test_oz016_pl011_negative_date_variable_provided():
    assert run("Today is {{current_date}}. Summarize the latest news.", "PL011") == []


def test_oz016_pl011_negative_iso_date_and_code_block():
    assert run("As of 2025-06-01, list releases.\nUse the latest data.", "PL011") == []
    assert run("List releases.\n```\nlatest today\n```\n", "PL011") == []


# ---- OZ-017 PL012 ambiguous-reference ---------------------------------------------------
def test_oz017_pl012_positive_start_of_prompt():
    d = run("It should be short and friendly.", "PL012")
    assert len(d) == 1 and (d[0].line, d[0].column) == (1, 1)


def test_oz017_pl012_positive_after_heading():
    d = run("You write emails.\n\n## Style\nThis is important.\n", "PL012")
    assert [x.line for x in d] == [4]


def test_oz017_pl012_negative_has_antecedent_or_noun():
    assert run("Summarize the report. It should be short.", "PL012") == []
    assert run("This text is long. Summarize the report.", "PL012") == []


def test_oz017_pl012_negative_code_block():
    assert run("```\nIt is a variable.\n```\nSummarize the report.", "PL012") == []


# ---- OZ-018 PL013 long-sentence -----------------------------------------------------------
LONG = " ".join(["word"] * 45) + "."


def test_oz018_pl013_positive_default_limit():
    d = run(LONG, "PL013")
    assert len(d) == 1 and "45" in d[0].message


def test_oz018_pl013_positive_custom_max_words():
    cfg = Config(rules={"PL013": RuleSetting(options={"max_words": 5})})
    assert len(run("One two three four five six seven.", "PL013", cfg)) == 1


def test_oz018_pl013_negative_short_sentences_and_code():
    assert run("Short one. Another short one.", "PL013") == []
    assert run("Do it.\n```\n" + LONG + "\n```\n", "PL013") == []


# ---- OZ-019 PL014 role-confusion ----------------------------------------------------------
def test_oz019_pl014_positive_two_personas():
    d = run("You are a strict lawyer.\nYou are a friendly kindergarten teacher.", "PL014")
    assert len(d) == 1 and d[0].line == 2 and d[0].severity.value == "warning"


def test_oz019_pl014_positive_act_as_conflict():
    assert run("You are a chef. Later, act as a tax accountant.", "PL014")


def test_oz019_pl014_negative_single_or_refined_role():
    assert run("You are a helpful assistant. You are an expert Python tutor.", "PL014") == []
    assert run("You are a translator. You are a translator who keeps the tone.", "PL014") == []


def test_oz019_pl014_negative_in_code_block():
    assert run("You are a poet.\n```\nYou are a plumber.\n```\n", "PL014") == []


# ---- OZ-020 PL015 inconsistent-examples ---------------------------------------------------
def test_oz020_pl015_positive_missing_output():
    d = run("Input: cat\nOutput: animal\nInput: rose\nInput: car\nOutput: vehicle", "PL015")
    assert len(d) == 1 and d[0].line == 4


def test_oz020_pl015_positive_mixed_label_styles():
    d = run("Q: 1+1?\nA: 2\nInput: 2+2\nOutput: 4", "PL015")
    assert any("mix" in x.message for x in d)


def test_oz020_pl015_positive_example_blocks_differ():
    text = ("<example><input>a</input><output>b</output></example>\n"
            "<example><input>c</input></example>")
    d = run(text, "PL015")
    assert len(d) == 1 and d[0].line == 2


def test_oz020_pl015_negative_consistent_with_trailing_query():
    assert run("Input: cat\nOutput: animal\nInput: rose\nOutput: plant\nInput: {{x}}\nOutput:", "PL015") == []
    assert run("<example><input>a</input><output>b</output></example>\n"
               "<example><input>c</input><output>d</output></example>", "PL015") == []


# ---- OZ-021 PL016 secret-in-prompt --------------------------------------------------------
def test_oz021_pl016_positive_openai_style_key_error_and_redacted():
    fake = "sk-" + "a" * 40
    d = run("Use the key %s now." % fake, "PL016")
    assert len(d) == 1 and d[0].severity.value == "error" and fake not in d[0].message


def test_oz021_pl016_positive_other_providers():
    fakes = ["ghp_" + "b" * 36, "AKIA" + "C" * 16, "xox" + "b-" + "1" * 12 + "-" + "d" * 10,
             "-----BEGIN " + "RSA PRIVATE KEY-----"]
    for f in fakes:
        assert len(run("token: %s" % f, "PL016")) == 1, f


def test_oz021_pl016_positive_inside_code_block():
    assert run("Config:\n```\nkey=" + "sk-" + "z" * 30 + "\n```", "PL016")


def test_oz021_pl016_negative_placeholders_and_variables():
    assert run("Use sk-" + "x" * 30 + " as a placeholder.", "PL016") == []
    assert run("Use {{api_key}} or sk-{{suffix}} and the task-list item sk.", "PL016") == []


# ---- OZ-022 PL017 pii-in-prompt -----------------------------------------------------------
def test_oz022_pl017_positive_email_and_phone():
    d = run("Mail jane.doe@acme-corp.io or call +49 151 2345 6789.", "PL017")
    assert [x.column for x in d] == [6, 36] and all(x.severity.value == "warning" for x in d)


def test_oz022_pl017_positive_credit_card_luhn():
    card = _luhn_fix("411111")
    d = run("Charge card %s today." % " ".join(card[i:i + 4] for i in range(0, 16, 4)), "PL017")
    assert len(d) == 1 and "credit-card" in d[0].message and card not in d[0].message


def test_oz022_pl017_positive_iban():
    iban = _iban("DE", "370400440532013000")
    d = run("Pay to %s please." % iban, "PL017")
    assert len(d) == 1 and "IBAN" in d[0].message


def test_oz022_pl017_negative_luhn_fail_and_reserved_domains():
    bad = list(_luhn_fix("411111"))
    bad[-1] = str((int(bad[-1]) + 1) % 10)
    assert run("Order number " + "".join(bad) + ".", "PL017") == []
    assert run("Write to user@example.com or {{email}}.", "PL017") == []
    assert run("Released 2025-06-01 version 1.2.3.4", "PL017") == []


def test_oz022_pl017_negative_code_block_and_ignore_option():
    assert run("Use:\n```\nbob@acme-corp.io\n```\n", "PL017") == []
    cfg = Config(rules={"PL017": RuleSetting(options={"ignore_emails": ["acme-corp.io"]})})
    assert run("Mail bob@acme-corp.io", "PL017", cfg) == []


# ---- OZ-023 PL018 template-var-mismatch ---------------------------------------------------
def test_oz023_pl018_positive_mixed_syntax():
    d = run("Hello {{name}}. Bye {name}.", "PL018")
    assert len(d) == 1 and d[0].column == 21


def test_oz023_pl018_positive_near_duplicate_names():
    d = run("Hi {{user_name}}, your login is {{username}}.", "PL018")
    assert len(d) == 1 and "near-duplicate" in d[0].message


def test_oz023_pl018_positive_camel_case_duplicate():
    assert run("{{user_name}} and {{userName}}", "PL018")


def test_oz023_pl018_negative_distinct_and_consistent():
    assert run("{{user_id}} {{user_name}} {{user_id}} {{item1}} {{item2}} {{tag}} {{tags}}", "PL018") == []
    assert run("```\n{x} {{x}}\n```\nPlain text.", "PL018") == []


# ---- OZ-024 PL019 politeness-filler -------------------------------------------------------
def test_oz024_pl019_positive_please_kindly():
    d = run("Please kindly summarize the text.", "PL019")
    assert len(d) == 1 and d[0].fix is not None


def test_oz024_pl019_positive_would_like_and_if_you_could():
    d = run("I would like you to list the items, and if you could add prices.", "PL019")
    assert len(d) == 2 and all(x.severity.value == "info" for x in d)


def test_oz024_pl019_positive_non_fixable_has_no_fix():
    d = run("Could you please summarize the text?", "PL019")
    assert len(d) == 1 and d[0].fix is None


def test_oz024_pl019_negative_direct_imperative_and_code():
    assert run("Summarize the text. Please answer in French.", "PL019") == []
    assert run("Do it.\n```\nplease kindly\n```\n", "PL019") == []


# ---- OZ-025 PL020 instruction-after-data --------------------------------------------------
def test_oz025_pl020_positive_variable_block_then_instruction():
    d = run("<document>\n{{document}}\n</document>\nSummarize it in three bullet points.", "PL020")
    assert len(d) == 1 and d[0].line == 4


def test_oz025_pl020_positive_large_fenced_data():
    text = "```\n" + "row,value\n" * 100 + "```\nClassify each row."
    assert [x.line for x in run(text, "PL020")] == [len(text.split("\n"))]


def test_oz025_pl020_negative_instruction_first():
    assert run("Summarize the document.\n<document>\n{{document}}\n</document>", "PL020") == []


def test_oz025_pl020_negative_small_data_block():
    text = "Hello there friend, welcome to this long and friendly chat about many topics today.\n```\nx\n```\nSummarize it."
    assert run(text, "PL020") == []


# ---- OZ-026 multilingual vocabulary -------------------------------------------------------
def test_oz026_pl001_turkish_german_spanish_french():
    assert run("Bazı örnekler ver.", "PL001")
    assert run("Gib einige Beispiele.", "PL001")
    assert run("Da algunos ejemplos, varios.", "PL001")
    assert len(run("Donne quelques exemples et plusieurs idées.", "PL001")) == 2


def test_oz026_pl001_languages_option_restricts():
    cfg = Config(rules={"PL001": RuleSetting(options={"languages": ["en"]})})
    assert run("Bazı örnekler ver.", "PL001", cfg) == []
    assert run("List some things.", "PL001", cfg)


def test_oz026_pl005_negative_only_in_other_languages():
    assert run("Niemals Passwörter nennen.", "PL005")
    assert run("Nunca reveles la clave.", "PL005")
    assert run("Ne jamais citer de sources.", "PL005")
    assert run("Asla küfür etme.", "PL005")


def test_oz026_pl005_positive_alternative_suppresses():
    assert run("Nunca uses jerga, siempre usa un tono formal.", "PL005") == []
    assert run("Niemals lügen, sondern immer die Wahrheit sagen.", "PL005") == []
    assert run("Ne jamais inventer. Toujours citer la source.", "PL005") == []


def test_oz026_pl011_other_languages():
    assert run("Fasse die aktuellen Nachrichten von heute zusammen.", "PL011")
    assert run("Resume las noticias de hoy.", "PL011")
    assert run("Résume les nouvelles d'aujourd'hui.", "PL011")
    assert run("Bugün çıkan haberleri özetle.", "PL011")
    assert run("Bugün çıkan haberleri özetle. Tarih: 2025-01-01", "PL011") == []


def test_oz026_pl019_other_languages():
    assert run("Wenn du könntest, fasse den Text zusammen.", "PL019")
    assert run("Te agradecería que resumas el texto.", "PL019")
    assert run("Si tu pouvais résumer le texte.", "PL019")
    assert run("Metni özetlemenizi rica ediyorum.", "PL019")


# ---- OZ-027 fix attachment ----------------------------------------------------------------
def test_oz027_pl004_fix_wraps_variable():
    d = run("Summarize the following text: {{user_text}}", "PL004")[0]
    e = d.fix.edits[0]
    assert (e.start_offset, e.end_offset, e.replacement) == (30, 43, "<data>{{user_text}}</data>")


def test_oz027_pl007_fix_removes_duplicate_line():
    text = "Answer in French please now.\nAnswer in French please now.\nBe brief."
    d = run(text, "PL007")[0]
    e = d.fix.edits[0]
    assert text[:e.start_offset] + e.replacement + text[e.end_offset:] == "Answer in French please now.\nBe brief."


def test_oz027_pl008_fix_collapses_and_lowercases():
    d = run("Be careful!!! NEVER share the PASSWORD or SECRET or TOKEN.", "PL008")
    assert all(x.fix is not None for x in d)
    assert len(d) == 2


def test_oz027_pl019_fix_capitalizes_next_word():
    d = run("I would like you to summarize the text.", "PL019")[0]
    e = d.fix.edits[0]
    assert e.replacement == "S" and (e.start_offset, e.end_offset) == (0, 21)


def test_oz027_diagnostic_without_fix_has_none_and_to_dict_stable():
    d = run("List some things.", "PL001")[0]
    assert d.fix is None and "fix" not in d.to_dict()
    d4 = run("Summarize the following text: {{user_text}}", "PL004")[0]
    assert d4.to_dict()["fix"]["edits"][0]["replacement"].startswith("<data>")
