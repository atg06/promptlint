"""OZ-012: configuration and inline disables."""
from __future__ import annotations

import json

import pytest

from promptlint import Config, ConfigError, load_config
from conftest import run


def test_oz012_config_off_and_severity_override():
    cfg = Config.from_dict({"rules": {"PL001": "off", "PL005": "error", "shouting": "warning"}})
    assert run("Some things.", "PL001", cfg) == []
    assert run("Don't.", "PL005", cfg)[0].severity.value == "error"
    assert run("Stop!!!", "PL008", cfg)[0].severity.value == "warning"


def test_oz012_config_rule_options_array_form():
    cfg = Config.from_dict({"rules": {"PL006": ["error", {"max_tokens": 5}]}})
    d = run("word " * 50, "PL006", cfg)
    assert d and d[0].severity.value == "error"


@pytest.mark.parametrize("data", [
    {"bogus": 1}, {"rules": {"PL999": "off"}}, {"rules": {"PL001": "loud"}},
    {"max_tokens": -3}, {"include": "x"}, [],
])
def test_oz012_config_invalid_raises(data):
    with pytest.raises(ConfigError):
        Config.from_dict(data)


def test_oz012_load_config_discovers_json(tmp_path, monkeypatch):
    (tmp_path / ".promptlintrc.json").write_text(json.dumps({"rules": {"PL001": "off"}, "max_tokens": 10}))
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    cfg = load_config(None, sub)
    assert not cfg.setting("PL001").enabled and cfg.max_tokens == 10


def test_oz012_load_config_pyproject():
    tomllib = pytest.importorskip("tomllib")  # Python >= 3.11 only
    assert tomllib


def test_oz012_load_config_pyproject_table(tmp_path):
    pytest.importorskip("tomllib")
    (tmp_path / "pyproject.toml").write_text('[tool.promptlint]\nmax_tokens = 7\n[tool.promptlint.rules]\nPL001 = "off"\n')
    cfg = load_config(None, tmp_path)
    assert cfg.max_tokens == 7 and not cfg.setting("PL001").enabled


def test_oz012_explicit_missing_config_errors(tmp_path):
    with pytest.raises(ConfigError):
        load_config(str(tmp_path / "nope.json"))


def test_oz012_disable_next_line_hash_comment():
    text = "# promptlint-disable-next-line PL001\nGive some examples.\nGive some more."
    assert [d.line for d in run(text, "PL001")] == [3]


def test_oz012_disable_next_line_html_and_jinja_comments():
    assert run("<!-- promptlint-disable-next-line PL001 -->\nSome.", "PL001") == []
    assert run("{# promptlint-disable-next-line PL010 #}\nTODO", "PL010") == []


def test_oz012_disable_range_and_enable():
    text = "Some a.\n# promptlint-disable PL001\nSome b.\n# promptlint-enable PL001\nSome c."
    assert [d.line for d in run(text, "PL001")] == [1, 5]


def test_oz012_leading_disable_covers_file_level_rule():
    text = "# promptlint-disable PL006\n" + "word " * 100
    from promptlint import Config
    assert run(text, "PL006", Config(max_tokens=10)) == []


def test_oz012_disable_all_and_multiple_rules():
    assert run("# promptlint-disable-next-line\nSome TODO.") == []
    text = "# promptlint-disable-next-line PL001, PL010\nSome TODO."
    assert run(text) == []
    assert run("# promptlint-disable-next-line PL001\nSome TODO.", "PL010")


def test_oz012_include_exclude(tmp_path):
    from promptlint import lint_paths
    (tmp_path / "a.txt").write_text("Some.")
    (tmp_path / "b.txt").write_text("Some.")
    res = lint_paths([str(tmp_path)], Config(exclude=["b.txt"]))
    assert [r.path.rsplit("/", 1)[-1] for r in res] == ["a.txt"]
    res = lint_paths([str(tmp_path)], Config(include=["b.*"]))
    assert [r.path.rsplit("/", 1)[-1] for r in res] == ["b.txt"]
