"""OZ-028 / OZ-029: extractors and extractor-aware lint_paths."""
from __future__ import annotations

import json
import textwrap

import pytest

from promptlint import Config, lint_paths
from promptlint.extract import _yaml, extract_segments
from promptlint.linter import lint_source


def at(text, line, col, n):
    """The n characters of ``text`` starting at 1-based line/col."""
    return text.split("\n")[line - 1][col - 1:col - 1 + n]


def finding(text, path, rule):
    diags, _ = lint_source(text, path)
    found = [d for d in diags if d.rule_id == rule]
    assert found, "no %s in %r" % (rule, [(d.rule_id, d.line) for d in diags])
    return found[0]


@pytest.fixture(params=["pyyaml", "builtin"])
def yaml_mode(request, monkeypatch):
    if request.param == "pyyaml":
        pytest.importorskip("yaml")
    monkeypatch.setattr(_yaml, "USE_PYYAML", request.param == "pyyaml")
    return request.param


# ---------------------------------------------------------------- python (OZ-028)
PY = textwrap.dedent('''\
    import os
    SYSTEM_PROMPT = """You are a bot.
    Give some tips when asked.
    """
    DB_PATH = "data/prompts.sqlite"
    def run(client, name):
        prompt = f"Summarize the following text: {name}"
        msgs = [{"role": "system", "content": "Always answer in a few sentences please."},
                {"role": "assistant", "content": "Here are some words that should be skipped."}]
        return os.system("ls some files here")
''')


def test_oz028_python_maps_to_original_line_and_column():
    d = finding(PY, "a.py", "PL001")
    assert (d.line, d.column) == (3, 6)
    assert at(PY, d.line, d.column, 4) == "some"
    msg = [x for x in lint_source(PY, "a.py")[0] if x.rule_id == "PL001" and x.line == 8][0]
    assert msg.line == 8
    assert PY.split("\n")[msg.line - 1][msg.column - 1:].startswith("a few")


def test_oz028_python_fstring_placeholder_reaches_pl004():
    d = finding(PY, "a.py", "PL004")
    assert d.line == 7 and at(PY, d.line, d.column, 6) == "{name}"
    # .format fields are kept as written
    src = 'prompt = "Translate the following to French: {text}".format(text=t)\n'
    d = finding(src, "b.py", "PL004")
    assert at(src, d.line, d.column, 6) == "{text}"


def test_oz028_python_skips_non_prompts_and_assistant_turns():
    diags, tokens = lint_source(PY, "a.py")
    assert not any(d.line in (5, 9, 10) for d in diags)  # DB_PATH, assistant turn, os.system
    assert lint_source("x = 1\ndef f():\n    return 'hello there my friend'\n", "n.py") == ([], 0)
    assert lint_source("def broken(:\n", "bad.py") == ([], 0)  # syntax errors are silent


def test_oz028_python_escapes_and_implicit_concat_keep_columns():
    src = 'SYSTEM_PROMPT = ("Line one\\n"\n    "Use some caution\\t here ok")\n'
    d = finding(src, "e.py", "PL001")
    assert d.line == 2 and at(src, 2, d.column, 4) == "some"


# ---------------------------------------------------------------- yaml
YAML = textwrap.dedent('''\
    # agent
    name: x
    system: |
      You are a bot. Be nice to everyone always.
      Give some tips when asked.
    steps:
      - prompt: "Use some care when answering {q} today"
      - name: skip
        description: ignored value
    template: >
      Write a poem about {topic} in a few lines
''')


def test_oz028_yaml_block_scalar_and_quoted_map_to_source(yaml_mode):
    diags, _ = lint_source(YAML, "a.yaml")
    some = [d for d in diags if d.rule_id == "PL001"]
    for d in some:
        assert YAML.split("\n")[d.line - 1][d.column - 1:].startswith(("some", "a few"))
    assert {d.line for d in some} == {5, 7, 11}


def test_oz028_yaml_ignores_other_keys_and_survives_bad_input(yaml_mode):
    segs = extract_segments("a.yaml", YAML)
    assert all("ignored value" not in s.text for s in segs)
    assert extract_segments("a.yaml", "{unclosed: [1, 2\n") in (None, [])  # no crash
    two_docs = "---\nprompt: Use some care when you reply to me\n---\nsystem: Be brief and clear for all users\n"
    assert len(extract_segments("m.yml", two_docs)) == 2


def test_oz028_yaml_builtin_parser_features(monkeypatch):
    monkeypatch.setattr(_yaml, "USE_PYYAML", False)
    text = textwrap.dedent('''\
        base: &b
          instructions: 'It''s fine: use some tact in replies'
        inline: {prompt: "flow style prompt with some words", n: 3}
        items: [one, two]
        system:
          - first system line with enough words
          - second system line has more words
        flag: true
    ''')
    segs = extract_segments("f.yaml", text)
    texts = [s.text for s in segs]
    assert "It's fine: use some tact in replies" in texts
    assert "flow style prompt with some words" in texts
    assert "first system line with enough words" in texts
    d = finding(text, "f.yaml", "PL001")
    assert d.line == 2 and text.split("\n")[1][d.column - 1:].startswith("some")


# ---------------------------------------------------------------- json
CHAT = json.dumps({"model": "m", "messages": [
    {"role": "system", "content": "Be helpful and use some tact\\n with users"},
    {"role": "user", "content": [{"type": "text", "text": "Please check this email: ${body}"}]},
    {"role": "assistant", "content": "I will look at it right away now"}]}, indent=2).replace("\\\\n", "\\n")


def test_oz028_json_openai_chat_positions():
    d = finding(CHAT, "c.json", "PL001")
    assert CHAT.split("\n")[d.line - 1][d.column - 1:].startswith("some")
    d = finding(CHAT, "c.json", "PL004")
    assert CHAT.split("\n")[d.line - 1][d.column - 1:].startswith("${body}")


def test_oz028_json_skips_assistant_and_non_prompt_files():
    segs = extract_segments("c.json", CHAT)
    assert len(segs) == 2 and all("right away" not in s.text for s in segs)
    assert extract_segments("package.json", '{"name": "pkg", "version": "1.0.0"}') == []
    assert extract_segments("broken.json", "{not json") is None  # falls back to plain text


def test_oz028_json_unicode_escapes_keep_following_columns():
    text = '{"system": "caf\\u00e9 \\ud83d\\ude00 use some care in replies"}'
    d = finding(text, "u.json", "PL001")
    assert text[d.column - 1:].startswith("some")


# ---------------------------------------------------------------- markdown / ipynb / js
MD = "---\nname: helper\nsystem: Be kind and use some tact always\n---\n# Body\nAlways give some tips to users.\n"


def test_oz028_markdown_frontmatter_and_body():
    diags, _ = lint_source(MD, "a.md")
    lines = sorted(d.line for d in diags if d.rule_id == "PL001")
    assert lines == [3, 6]
    for d in diags:
        assert MD.split("\n")[d.line - 1][d.column - 1:].startswith("some")


def test_oz028_markdown_without_frontmatter_is_plain_text():
    assert extract_segments("a.md", "# Title\nUse some tips.\n") is None
    assert extract_segments("a.txt", "x") is None


def _nb(*cells):
    return json.dumps({"cells": list(cells), "metadata": {}, "nbformat": 4}, indent=1)


def test_oz028_ipynb_markdown_and_code_cells():
    nb = _nb(
        {"cell_type": "markdown", "metadata": {}, "source": ["# Notes\n", "Always give some tips to users.\n"]},
        {"cell_type": "code", "metadata": {}, "outputs": [], "execution_count": None,
         "source": ["%matplotlib inline\n", "SYSTEM_PROMPT = 'Reply briefly and use some tact'\n",
                    "x = f'Summarize the following text: {txt}'\n", "prompt = f\"Summarize the following text: {txt}\"\n"]})
    diags, _ = lint_source(nb, "n.ipynb")
    some = [d for d in diags if d.rule_id == "PL001"]
    assert len(some) == 2
    for d in some:
        assert nb.split("\n")[d.line - 1][d.column - 1:].startswith("some")
    d = finding(nb, "n.ipynb", "PL004")
    assert nb.split("\n")[d.line - 1][d.column - 1:].startswith("{txt}")


def test_oz028_ipynb_invalid_falls_back():
    assert extract_segments("n.ipynb", "not json") is None
    assert extract_segments("n.ipynb", json.dumps({"cells": []})) == []


TS = textwrap.dedent('''\
    import dedent from "dedent";
    export const systemPrompt = `You are a bot.
    Use some tact with ${user.name} and \\`quote\\` them.`;
    const config = { instructions: "Be brief and use some tact please", path: "a/b" };
    const msgs = [{ role: "user", content: `Summarize the following text: ${text}` }];
    const url = "https://example.com/prompt";
''')


def test_oz028_ts_template_literals_and_properties():
    diags, _ = lint_source(TS, "p.ts")
    some = [d for d in diags if d.rule_id == "PL001"]
    assert {d.line for d in some} == {3, 4}
    for d in some:
        assert TS.split("\n")[d.line - 1][d.column - 1:].startswith("some")
    pl004 = [d for d in lint_source(TS, "p.ts")[0] if d.rule_id == "PL004"]
    assert {d.line for d in pl004} == {3, 5}
    d = [d for d in pl004 if d.line == 5][0]
    assert TS.split("\n")[4][d.column - 1:].startswith("${text}")


def test_oz028_js_ignores_unrelated_strings():
    segs = extract_segments("a.js", 'const url = "https://example.com/prompt";\nconst a = {x: `hello there my friend`};\n')
    assert segs == []


# ---------------------------------------------------------------- lint_paths (OZ-029)
def test_oz029_plain_text_unchanged_and_py_requires_explicit_path(tmp_path):
    (tmp_path / "p.txt").write_text("Use some tips.\n")
    (tmp_path / "app.py").write_text(PY)
    res = lint_paths([str(tmp_path)])
    assert [r.path.rsplit("/", 1)[-1] for r in res] == ["p.txt"]
    assert res[0].diagnostics[0].line == 1 and res[0].diagnostics[0].column == 5
    res = lint_paths([str(tmp_path / "app.py")])
    assert res and res[0].diagnostics and res[0].tokens > 0


def test_oz029_config_include_scans_python_in_directories(tmp_path):
    (tmp_path / "app.py").write_text(PY)
    (tmp_path / "empty.py").write_text("print('hi')\n")
    res = lint_paths([str(tmp_path)], Config(include=["*.py"]))
    by = {r.path.rsplit("/", 1)[-1]: r for r in res}
    assert set(by) == {"app.py", "empty.py"}
    assert by["empty.py"].diagnostics == [] and by["app.py"].diagnostics


def test_oz029_directives_work_inside_strings():
    src = 'prompt = """Use some tips here please\n<!-- promptlint-disable-next-line PL001 -->\nUse some more tips here.\n"""\n'
    diags, _ = lint_source(src, "d.py")
    assert [d.line for d in diags if d.rule_id == "PL001"] == [1]


def test_oz029_message_line_references_point_to_original_lines():
    src = 'x = 1\nprompt = """Always cite your sources when you answer.\nAlways cite your sources when you answer.\n"""\n'
    d = finding(src, "dup.py", "PL007")
    assert d.line == 3 and "line 2" in d.message
