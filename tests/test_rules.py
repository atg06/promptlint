"""Rule tests. Every rule: >=2 positive, >=1 negative (OZ-002..OZ-011)."""
from __future__ import annotations

from conftest import run


# ---- OZ-002 PL001 vague-quantifier --------------------------------------------------
def test_oz002_pl001_positive_some():
    d = run("List some examples.", "PL001")
    assert len(d) == 1 and (d[0].line, d[0].column) == (1, 6)


def test_oz002_pl001_positive_multiple_phrases_and_position():
    d = run("Line one.\nUse a few words, several times, etc.", "PL001")
    assert [(x.line, x.column) for x in d] == [(2, 5), (2, 18), (2, 33)]


def test_oz002_pl001_positive_as_needed_case_insensitive():
    assert run("Retry AS NEEDED and so on.", "PL001")[0].message.find("AS NEEDED") != -1


def test_oz002_pl001_negative_exact_and_substrings():
    assert run("List 3 examples. Someone sometimes handles something.", "PL001") == []


def test_oz002_pl001_negative_inside_code_block_and_inline():
    assert run("Do it.\n```\nsome etc.\n```\nUse `some` here.", "PL001") == []


def test_oz002_pl001_option_extra_words():
    from promptlint import Config
    from promptlint.config import RuleSetting
    cfg = Config(rules={"PL001": RuleSetting(options={"extra_words": ["roughly"]})})
    assert run("About roughly ten.", "PL001", cfg)


# ---- OZ-003 PL002 conflicting-instructions --------------------------------------------
def test_oz003_pl002_positive_concise_vs_detailed():
    d = run("Be concise.\nBe detailed.", "PL002")
    assert len(d) == 1 and d[0].line == 2 and d[0].severity.value == "error"


def test_oz003_pl002_positive_bullets_vs_no_lists():
    d = run("Use bullet points. Never use lists.", "PL002")
    assert len(d) == 1


def test_oz003_pl002_positive_json_vs_plain_text():
    assert run("Respond in JSON. Respond in plain text.", "PL002")
    assert run("Answer as JSON only. No JSON please.", "PL002")


def test_oz003_pl002_negative_single_negation_is_not_conflict():
    assert run("Never use bullet points.", "PL002") == []
    assert run("Be concise. Answer in JSON.", "PL002") == []


# ---- OZ-004 PL003 missing-output-format -----------------------------------------------
LONG = ("You are a friendly assistant who helps customers with questions about their orders and "
        "accounts while keeping a warm tone and thinking carefully about what each person needs "
        "right now before giving any kind of help at all today, thanks.")


def test_oz004_pl003_positive_long_without_format():
    d = run(LONG, "PL003")
    assert len(d) == 1 and (d[0].line, d[0].column) == (1, 1)


def test_oz004_pl003_positive_leading_blank_lines_position():
    d = run("\n\n" + LONG, "PL003")
    assert d[0].line == 3


def test_oz004_pl003_negative_has_format():
    assert run(LONG + " Respond with a JSON object.", "PL003") == []
    assert run(LONG + " Use a markdown table.", "PL003") == []


def test_oz004_pl003_negative_short_prompt():
    assert run("Translate to French.", "PL003") == []


# ---- OZ-005 PL004 unsafe-interpolation ------------------------------------------------
def test_oz005_pl004_positive_all_syntaxes():
    text = ("Summarize the following text carefully.\n"
            "A: {{ a }}\nB: {b}\nC: ${c}\nD: $d\n")
    d = run(text, "PL004")
    assert [(x.line, x.column) for x in d] == [(2, 4), (3, 4), (4, 4), (5, 4)]


def test_oz005_pl004_positive_after_closed_tag_block():
    text = "Classify the ticket below.\n<a>x</a>\nTicket: {{body}}"
    assert len(run(text, "PL004")) == 1


def test_oz005_pl004_negative_in_xml_delimiters():
    assert run("Summarize the document carefully.\n<doc>\n{{text}}\n</doc>", "PL004") == []


def test_oz005_pl004_negative_in_fence_triple_quotes_and_backticks():
    assert run("Summarize the document carefully.\n```\n{{text}}\n```", "PL004") == []
    assert run('Summarize the document carefully.\n"""\n{{text}}\n"""', "PL004") == []
    assert run("Summarize the document carefully using `{{text}}` only.", "PL004") == []


def test_oz005_pl004_negative_no_preceding_instruction_and_json_braces():
    assert run("{{text}}\nSummarize it.", "PL004") == []
    assert run('Return {"a": 1} and cost is $5 or {1}.', "PL004") == []


def test_oz005_pl004_option_ignore():
    from promptlint import Config
    from promptlint.config import RuleSetting
    cfg = Config(rules={"PL004": RuleSetting(options={"ignore": ["lang"]})})
    assert run("Translate the following text into: {{lang}}", "PL004", cfg) == []


# ---- OZ-006 PL005 negative-only-instruction -------------------------------------------
def test_oz006_pl005_positive_dont():
    d = run("Don't be verbose.", "PL005")
    assert len(d) == 1 and d[0].column == 1


def test_oz006_pl005_positive_never_and_do_not():
    assert len(run("Never share secrets.\nDo not guess.", "PL005")) == 2


def test_oz006_pl005_negative_with_alternative():
    assert run("Don't guess; ask a clarifying question.", "PL005") == []
    assert run("Never use jargon, but explain terms simply.", "PL005") == []
    assert run("Do not guess. Instead, ask the user.", "PL005") == []


def test_oz006_pl005_negative_code_block():
    assert run("Be kind.\n```\ndon't do it\n```", "PL005") == []


# ---- OZ-007 PL006 token-budget --------------------------------------------------------
def test_oz007_pl006_positive_over_default_budget():
    d = run("word " * 5000, "PL006")
    assert len(d) == 1 and d[0].line == 1


def test_oz007_pl006_positive_config_max_tokens():
    from promptlint import Config
    d = run("word " * 100, "PL006", Config(max_tokens=20))
    assert len(d) == 1 and "budget of 20" in d[0].message


def test_oz007_pl006_negative_under_budget():
    assert run("word " * 100, "PL006") == []


# ---- OZ-008 PL007 duplicate-instruction -----------------------------------------------
def test_oz008_pl007_positive_exact_duplicate():
    d = run("Always answer in French.\nBe polite.\nAlways answer in French.", "PL007")
    assert len(d) == 1 and d[0].line == 3 and "line 1" in d[0].message


def test_oz008_pl007_positive_normalised_duplicate():
    d = run("Always answer in French.  \nalways, ANSWER in french!", "PL007")
    assert len(d) == 1 and d[0].line == 2


def test_oz008_pl007_negative_distinct_and_short():
    assert run("Answer in French. Answer in German.", "PL007") == []
    assert run("Be kind.\nBe kind.", "PL007") == []


# ---- OZ-009 PL008 shouting ------------------------------------------------------------
def test_oz009_pl008_positive_exclamations():
    d = run("Do it!!!", "PL008")
    assert len(d) == 1 and d[0].column == 6


def test_oz009_pl008_positive_important_spam():
    d = run("IMPORTANT a. IMPORTANT b. IMPORTANT c. IMPORTANT d.", "PL008")
    assert len(d) == 1 and "4 times" in d[0].message and d[0].column == 40


def test_oz009_pl008_positive_caps_words():
    d = run("NEVER do THAT, ALWAYS do THIS, MUST obey.", "PL008")
    assert len(d) == 1 and d[0].column == 1


def test_oz009_pl008_negative_acronyms_and_templates():
    assert run("Parse the JSON from the API and the SQL from the PDF via HTTP.", "PL008") == []
    assert run("Use {{FIRST_NAME}} ${LAST_NAME} and $COMPANY_NAME and {% if X %}.", "PL008") == []
    assert run("Be careful! Really!!", "PL008") == []


# ---- OZ-010 PL009 unclosed-tag --------------------------------------------------------
def test_oz010_pl009_positive_unclosed_tag():
    d = run("<context>\nhello\n", "PL009")
    assert len(d) == 1 and (d[0].line, d[0].column, d[0].end_column) == (1, 1, 10)


def test_oz010_pl009_positive_unexpected_close_and_mismatch():
    assert "Unexpected closing" in run("text\n</b>\n", "PL009")[0].message
    d = run("<a>\n<b>\n</a>\n", "PL009")
    assert len(d) == 1 and "<b>" in d[0].message


def test_oz010_pl009_positive_unclosed_fence():
    d = run("Intro.\n```python\nprint(1)\n", "PL009")
    assert len(d) == 1 and d[0].line == 2 and "fence" in d[0].message


def test_oz010_pl009_negative_balanced():
    assert run("<a>\n<b>x</b>\n</a>\n```\ncode\n```\n<br>\n<img src=\"x\">\n<hr/>", "PL009") == []


def test_oz010_pl009_negative_prose_mention_and_comparison():
    assert run("Read the text inside the <message> tags.\n<message>\nhi\n</message>", "PL009") == []
    assert run("If a < b then use <your name> here.", "PL009") == []


# ---- OZ-011 PL010 undefined-placeholder -----------------------------------------------
def test_oz011_pl010_positive_markers():
    d = run("TODO fix\nTBD here XXX and FIXME", "PL010")
    assert [(x.line, x.column) for x in d] == [(1, 1), (2, 1), (2, 10), (2, 18)]


def test_oz011_pl010_positive_insert_and_angle_placeholder():
    d = run("Hello [INSERT name here], <placeholder> and <your company>.", "PL010")
    assert len(d) == 3 and d[0].severity.value == "error"


def test_oz011_pl010_negative_template_vars_and_code():
    assert run("Hello {{name}}.\n```\nTODO\n```\nUse `TBD` literally.", "PL010") == []
    assert run("Todo lists and tbdx are fine.", "PL010") == []
