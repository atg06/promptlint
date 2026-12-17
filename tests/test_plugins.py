"""OZ-035 custom regex rules and OZ-036 plugins."""
from __future__ import annotations

import json
import sys
import textwrap
import warnings

import pytest

from promptlint import lint_text, plugins
from promptlint.cli import main
from promptlint.config import Config, ConfigError, load_config
from promptlint.rules import get_rule


@pytest.fixture(autouse=True)
def _clean():
    plugins.reset()
    before = set(sys.modules)
    yield
    plugins.reset()
    for m in set(sys.modules) - before:
        if m.startswith("plug_"):
            del sys.modules[m]


def cfg(**data):
    return Config.from_dict(data)


# ---------------------------------------------------------------- OZ-035
def test_oz035_custom_rule_fires_with_severity_and_message():
    c = cfg(custom_rules=[{"id": "ACME-001", "pattern": r"\bacme corp\b", "flags": "i",
                           "message": "Use the brand name 'Acme'.", "severity": "error"}])
    ds = lint_text("Welcome to ACME Corp today.\n", "a.txt", c)
    d = [x for x in ds if x.rule_id == "ACME-001"][0]
    assert d.severity.value == "error" and (d.line, d.column, d.end_column) == (1, 12, 21)
    assert "Acme" in d.message


def test_oz035_auto_ids_have_custom_prefix_and_defaults():
    c = cfg(custom_rules=[{"pattern": "foo"}, {"pattern": "bar", "message": "bar: {match}"}])
    assert [r["id"] for r in c.custom_rules] == ["CUSTOM-001", "CUSTOM-002"]
    ds = lint_text("foo and bar\n", "a.txt", c)
    ids = {d.rule_id: d for d in ds}
    assert ids["CUSTOM-001"].severity.value == "warning" and ids["CUSTOM-002"].message == "bar: bar"


def test_oz035_invalid_regex_is_config_error_with_clear_message():
    with pytest.raises(ConfigError) as e:
        cfg(custom_rules=[{"id": "X1", "pattern": "(unclosed"}])
    assert "X1" in str(e.value) and "regular expression" in str(e.value)


@pytest.mark.parametrize("entry,needle", [
    ({"pattern": ""}, "pattern"),
    ({"id": "1bad", "pattern": "x"}, "invalid id"),
    ({"id": "PL001", "pattern": "x"}, "built-in"),
    ({"pattern": "x", "severity": "loud"}, "severity"),
    ({"pattern": "x", "flags": "z"}, "flag"),
    ({"pattern": "x", "bogus": 1}, "unknown key"),
])
def test_oz035_validation_errors(entry, needle):
    with pytest.raises(ConfigError, match=needle):
        cfg(custom_rules=[entry])


def test_oz035_duplicate_ids_rejected():
    with pytest.raises(ConfigError, match="duplicate"):
        cfg(custom_rules=[{"id": "A", "pattern": "x"}, {"id": "a", "pattern": "y"}])


def test_oz035_rules_section_can_tune_and_disable_custom_rules():
    c = cfg(custom_rules=[{"id": "ACME-1", "pattern": "foo"}], rules={"ACME-1": "info"})
    assert lint_text("foo\n", "a.txt", c)[0].severity.value == "info"
    c = cfg(custom_rules=[{"id": "ACME-1", "pattern": "foo"}], rules={"ACME-1": "off"})
    assert not [d for d in lint_text("foo\n", "a.txt", c) if d.rule_id == "ACME-1"]


def test_oz035_inline_directive_disables_custom_rule():
    c = cfg(custom_rules=[{"id": "ACME-1", "pattern": "foo"}])
    text = "# promptlint-disable-next-line ACME-1\nfoo\nfoo\n"
    lines = [d.line for d in lint_text(text, "a.txt", c) if d.rule_id == "ACME-1"]
    assert lines == [3]


def test_oz035_empty_matches_do_not_loop():
    c = cfg(custom_rules=[{"id": "E1", "pattern": "x*"}])
    assert [d for d in lint_text("abc xx\n", "a.txt", c) if d.rule_id == "E1"][0].column == 5


def test_oz035_cli_bad_regex_exit_2(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rc = tmp_path / "rc.json"
    rc.write_text(json.dumps({"custom_rules": [{"id": "B", "pattern": "["}]}))
    (tmp_path / "a.txt").write_text("hello\n")
    assert main(["-c", str(rc), "--no-cache", "a.txt"]) == 2
    err = capsys.readouterr().err
    assert "config error" in err and "invalid regular expression" in err


def test_oz035_cli_custom_rule_end_to_end_incl_sarif_and_list_rules(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rc = tmp_path / "rc.json"
    rc.write_text(json.dumps({"custom_rules": [{"id": "ACME-1", "pattern": "foo", "severity": "error"}]}))
    (tmp_path / "a.txt").write_text("say foo please\n")
    assert main(["-c", str(rc), "--no-cache", "-f", "sarif", "a.txt"]) == 1
    sarif = json.loads(capsys.readouterr().out)
    run = sarif["runs"][0]
    assert run["results"][0]["ruleId"] == "ACME-1"
    assert run["tool"]["driver"]["rules"][run["results"][0]["ruleIndex"]]["id"] == "ACME-1"
    assert main(["-c", str(rc), "--list-rules"]) == 0
    assert "ACME-1" in capsys.readouterr().out
    assert get_rule("acme-1") is not None


def test_oz035_custom_rules_inherited_through_extends(tmp_path):
    (tmp_path / "base.json").write_text(json.dumps({"custom_rules": [{"pattern": "foo"}]}))
    (tmp_path / "top.json").write_text(json.dumps({"extends": ["base.json"], "custom_rules": [{"pattern": "bar"}]}))
    c = load_config(str(tmp_path / "top.json"))
    assert sorted(r["id"] for r in c.custom_rules) == ["CUSTOM-001", "CUSTOM-002"]
    assert {r["pattern"] for r in c.custom_rules} == {"foo", "bar"}


def test_oz035_cache_distinguishes_custom_rules(tmp_path):
    from promptlint.cache import config_hash
    a = cfg(custom_rules=[{"pattern": "foo"}])
    b = cfg(custom_rules=[{"pattern": "bar"}])
    assert config_hash(a) != config_hash(b) != config_hash(Config())


# ---------------------------------------------------------------- OZ-036
PLUGIN_RULES = '''
from promptlint.rules.base import Rule
from promptlint.models import Severity

class NoPotato(Rule):
    id = "PLG001"
    name = "no-potato"
    description = "No potatoes."
    default_severity = Severity.ERROR
    def check(self, prompt, options=None):
        i = prompt.text.find("potato")
        return [] if i < 0 else [self.make(prompt, i, i + 6, "No potatoes allowed.")]

RULES = [NoPotato()]
'''
PLUGIN_REGISTER = '''
from promptlint.rules.base import Rule

class Tomato(Rule):
    id = "PLG002"
    name = "no-tomato"
    def check(self, prompt, options=None):
        i = prompt.text.find("tomato")
        return [] if i < 0 else [self.make(prompt, i, i + 6, "No tomatoes.")]

def register(registry):
    registry.add(Tomato())
'''


def test_oz036_module_with_RULES_list(tmp_path):
    (tmp_path / "plug_a.py").write_text(PLUGIN_RULES)
    c = Config.from_dict({"plugins": ["plug_a"]}, str(tmp_path / "rc.json"))
    ds = lint_text("one potato\n", "a.txt", c)
    assert [d.rule_id for d in ds if d.rule_id == "PLG001"] == ["PLG001"]


def test_oz036_module_with_register_function(tmp_path):
    (tmp_path / "plug_b.py").write_text(PLUGIN_REGISTER)
    c = Config.from_dict({"plugins": ["plug_b"]}, str(tmp_path / "rc.json"))
    assert any(d.rule_id == "PLG002" for d in lint_text("a tomato\n", "a.txt", c))


def test_oz036_rule_severity_override_and_off(tmp_path):
    (tmp_path / "plug_a.py").write_text(PLUGIN_RULES)
    rc = str(tmp_path / "rc.json")
    c = Config.from_dict({"plugins": ["plug_a"], "rules": {"PLG001": "info"}}, rc)
    assert [d for d in lint_text("potato\n", "a.txt", c) if d.rule_id == "PLG001"][0].severity.value == "info"
    c = Config.from_dict({"plugins": ["plug_a"], "rules": {"no-potato": "off"}}, rc)
    assert not [d for d in lint_text("potato\n", "a.txt", c) if d.rule_id == "PLG001"]


def test_oz036_missing_module_and_bad_module_are_config_errors(tmp_path):
    with pytest.raises(ConfigError, match="cannot be imported"):
        Config.from_dict({"plugins": ["plug_does_not_exist"]}, str(tmp_path / "rc.json"))
    (tmp_path / "plug_empty.py").write_text("X = 1\n")
    with pytest.raises(ConfigError, match="neither RULES nor register"):
        Config.from_dict({"plugins": ["plug_empty"]}, str(tmp_path / "rc.json"))
    (tmp_path / "plug_boom.py").write_text("raise RuntimeError('boom')\n")
    with pytest.raises(ConfigError, match="boom"):
        Config.from_dict({"plugins": ["plug_boom"]}, str(tmp_path / "rc.json"))
    (tmp_path / "plug_dup.py").write_text(PLUGIN_RULES.replace("PLG001", "PL001"))
    with pytest.raises(ConfigError, match="already defined"):
        Config.from_dict({"plugins": ["plug_dup"]}, str(tmp_path / "rc.json"))
    (tmp_path / "plug_notrule.py").write_text("RULES = [object()]\n")
    with pytest.raises(ConfigError, match="not a rule"):
        Config.from_dict({"plugins": ["plug_notrule"]}, str(tmp_path / "rc.json"))


def test_oz036_plugins_must_be_list_of_strings():
    with pytest.raises(ConfigError, match="plugins"):
        Config.from_dict({"plugins": "x"})


def test_oz036_entry_point_group_is_loaded(monkeypatch, tmp_path):
    (tmp_path / "plug_ep.py").write_text(PLUGIN_RULES.replace("PLG001", "EPR001"))
    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib
    import importlib.metadata as md

    class EP:
        name = "demo"
        def load(self):
            return importlib.import_module("plug_ep")

    class Eps(list):
        def select(self, group):
            return Eps(e for e in self if group == "promptlint.rules")

    monkeypatch.setattr(md, "entry_points", lambda: Eps([EP()]))
    plugins.reset()
    ds = lint_text("a potato\n", "a.txt", Config())
    assert [d.rule_id for d in ds if d.rule_id == "EPR001"]
    assert get_rule("EPR001") is not None


def test_oz036_entry_point_py39_dict_style_and_broken_entry_warns(monkeypatch):
    import importlib.metadata as md

    class Bad:
        name = "bad"
        def load(self):
            raise ImportError("nope")

    monkeypatch.setattr(md, "entry_points", lambda: {"promptlint.rules": [Bad()], "other": []})
    plugins.reset()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        assert plugins.entry_point_rules() == []
    assert any("failed to load" in str(x.message) for x in w)


def test_oz036_entry_point_may_be_register_callable(monkeypatch):
    import importlib.metadata as md
    from promptlint.rules.base import Rule

    class R(Rule):
        id = "EPR002"
        def check(self, prompt, options=None):
            return []

    class EP:
        name = "fn"
        def load(self):
            return lambda registry: registry.add(R())

    monkeypatch.setattr(md, "entry_points", lambda: {"promptlint.rules": [EP()]})
    plugins.reset()
    assert [r.id for r in plugins.entry_point_rules()] == ["EPR002"]


def test_oz036_cli_with_plugin_config_end_to_end(tmp_path, capsys, monkeypatch):
    (tmp_path / "plug_a.py").write_text(PLUGIN_RULES)
    rc = tmp_path / ".promptlintrc.json"
    rc.write_text(json.dumps({"plugins": ["plug_a"]}))
    (tmp_path / "a.txt").write_text("a potato\n")
    monkeypatch.chdir(tmp_path)
    assert main(["--no-cache", "--no-color", "a.txt"]) == 1
    assert "PLG001" in capsys.readouterr().out
    assert main(["--explain", "PLG001"]) == 0


def test_oz036_cache_invalidated_when_plugin_source_changes(tmp_path):
    from promptlint.cache import config_hash
    (tmp_path / "plug_a.py").write_text(PLUGIN_RULES)
    rc = str(tmp_path / "rc.json")
    c = Config.from_dict({"plugins": ["plug_a"]}, rc)
    h1 = config_hash(c)
    (tmp_path / "plug_a.py").write_text(PLUGIN_RULES + "\n# changed\n")
    assert config_hash(c) != h1
