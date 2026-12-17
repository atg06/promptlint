"""Faz B CLI: OZ-033 fix, OZ-034 presets/extends, OZ-039 CLI extras, OZ-040 tokenizer."""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

from promptlint import plugins, tokens
from promptlint.cli import fix_text, main
from promptlint.config import Config, ConfigError, load_config
from promptlint.rules import ALL_RULES

SLOPPY = ("Please kindly help the user, thank you so much.\n"
          "Be concise.\nBe concise.\n"
          "Summarize {{ user_input }} for me.\n")


@pytest.fixture(autouse=True)
def _clean():
    plugins.reset()
    tokens.use("heuristic")
    yield
    plugins.reset()
    tokens.use("heuristic")


def run(capsys, *argv):
    code = main(list(argv))
    cap = capsys.readouterr()
    return code, cap.out, cap.err


# ---------------------------------------------------------------- OZ-033
def test_oz033_fix_applies_iteratively_and_reaches_fixed_point(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text(SLOPPY)
    code, out, err = run(capsys, "--fix", "--no-cache", "--no-color", str(f))
    new = f.read_text()
    assert "kindly" not in new and "<data>{{ user_input }}</data>" in new
    assert "fixed" in err
    # running again changes nothing: fixed point
    before = f.read_text()
    run(capsys, "--fix", "--no-cache", str(f))
    assert f.read_text() == before


def test_oz033_fix_text_stops_within_max_passes():
    new, applied, skipped = fix_text(SLOPPY, "a.txt", Config())
    assert applied >= 2 and skipped == 0
    again, n2, _ = fix_text(new, "a.txt", Config())
    assert again == new and n2 == 0


def test_oz033_dry_run_prints_diff_and_changes_nothing(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text(SLOPPY)
    code, out, err = run(capsys, "--fix-dry-run", "--no-cache", "--no-color", str(f))
    assert f.read_text() == SLOPPY
    assert "--- a/" in out and "+++ b/" in out and "-Please kindly help" in out
    assert "would fix" in err


def test_oz033_dry_run_machine_format_keeps_stdout_clean(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text(SLOPPY)
    code, out, err = run(capsys, "--fix-dry-run", "-f", "json", "--no-cache", str(f))
    json.loads(out)  # diff went to stderr
    assert "--- a/" in err


def test_oz033_python_string_fix_is_mapped_to_file_offsets(tmp_path, capsys):
    f = tmp_path / "p.py"
    src = 'SYSTEM_PROMPT = """You are a helpful assistant.\nPlease kindly answer politely, thank you so much.\nRespond in JSON."""\n'
    f.write_text(src)
    run(capsys, "--fix", "--no-cache", str(f))
    new = f.read_text()
    assert new != src and "kindly" not in new and new.startswith('SYSTEM_PROMPT = """You are')
    compile(new, "p.py", "exec")


def test_oz033_yaml_unsafe_fix_is_skipped_and_reported(tmp_path, capsys):
    f = tmp_path / "s.yaml"
    src = ("system: |\n  You are a helpful assistant that answers questions.\n"
           "  Always cite your sources when you answer a question about the product.\n"
           "  Always cite your sources when you answer a question about the product.\n"
           "  Respond in JSON.\n")
    f.write_text(src)
    code, out, err = run(capsys, "--fix", "--no-cache", str(f))
    assert f.read_text() == src  # deleting the duplicate line would need re-indentation: skipped
    assert "skipped" in err


def test_oz033_json_escaped_text_is_not_touched(tmp_path, capsys):
    f = tmp_path / "c.json"
    src = json.dumps({"system_prompt": "Please kindly help.\\nBe nice.\nRespond in JSON."})
    f.write_text(src)
    run(capsys, "--fix", "--no-cache", str(f))
    json.loads(f.read_text())  # still valid JSON whatever happened


def test_oz033_crlf_is_preserved(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_bytes(SLOPPY.replace("\n", "\r\n").encode())
    run(capsys, "--fix", "--no-cache", str(f))
    raw = f.read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")


def test_oz033_flag_conflicts_exit_2(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text("hi")
    assert run(capsys, "--fix", "--fix-dry-run", str(f))[0] == 2
    assert run(capsys, "--fix", "--stdin")[0] == 2


# ---------------------------------------------------------------- OZ-034
def _cfg(tmp_path, name, data):
    p = tmp_path / name
    p.write_text(json.dumps(data))
    return p


def test_oz034_presets_recommended_strict_all():
    rec = Config.from_dict({"extends": ["promptlint:recommended"]})
    assert rec.setting("PL008").enabled is False and rec.setting("PL001").enabled is True
    strict = Config.from_dict({"extends": "promptlint:strict"})
    assert strict.setting("PL001").severity.value == "error"      # warning -> error
    assert strict.setting("PL003").severity.value == "warning"    # info -> warning
    assert strict.setting("PL002").severity.value == "error"
    allc = Config.from_dict({"extends": ["promptlint:all"]})
    assert all(allc.setting(r.id).enabled and allc.setting(r.id).severity is r.default_severity for r in ALL_RULES)


def test_oz034_own_rules_override_preset():
    cfg = Config.from_dict({"extends": ["promptlint:strict"], "rules": {"PL001": "info", "PL002": "off"}})
    assert cfg.setting("PL001").severity.value == "info" and cfg.setting("PL002").enabled is False


def test_oz034_unknown_preset_is_config_error():
    with pytest.raises(ConfigError, match="unknown preset"):
        Config.from_dict({"extends": ["promptlint:nope"]})


def test_oz034_chained_file_extends_and_relative_paths(tmp_path):
    _cfg(tmp_path, "base.json", {"rules": {"PL001": "error"}, "max_tokens": 50, "exclude": ["x/*"]})
    sub = tmp_path / "sub"
    sub.mkdir()
    _cfg(sub, "mid.json", {"extends": ["../base.json"], "rules": {"PL003": "off"}})
    top = _cfg(tmp_path, "top.json", {"extends": ["sub/mid.json"], "rules": {"PL005": "warning"}})
    cfg = load_config(str(top))
    assert cfg.setting("PL001").severity.value == "error"
    assert cfg.setting("PL003").enabled is False and cfg.setting("PL005").severity.value == "warning"
    assert cfg.max_tokens == 50 and cfg.exclude == ["x/*"]


def test_oz034_extends_cycle_is_detected(tmp_path):
    _cfg(tmp_path, "a.json", {"extends": ["b.json"]})
    _cfg(tmp_path, "b.json", {"extends": ["a.json"]})
    with pytest.raises(ConfigError, match="circular"):
        load_config(str(tmp_path / "a.json"))
    _cfg(tmp_path, "self.json", {"extends": ["self.json"]})
    with pytest.raises(ConfigError, match="circular"):
        load_config(str(tmp_path / "self.json"))


def test_oz034_missing_extended_file(tmp_path):
    p = _cfg(tmp_path, "a.json", {"extends": ["nope.json"]})
    with pytest.raises(ConfigError, match="not found"):
        load_config(str(p))


def test_oz034_cli_strict_preset_changes_exit_code(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = tmp_path / "a.txt"
    f.write_text("Give some examples. Respond in JSON.\n")
    assert run(capsys, "--no-cache", str(f))[0] == 0              # PL001 is only a warning
    cfg = _cfg(tmp_path, "rc.json", {"extends": ["promptlint:strict"]})
    assert run(capsys, "--no-cache", "-c", str(cfg), str(f))[0] == 1


# ---------------------------------------------------------------- OZ-039
def test_oz039_quiet_hides_warnings_and_info(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = tmp_path / "a.txt"
    f.write_text("Give some examples.\nTODO fix this.\n")
    _, out, _ = run(capsys, "--no-cache", "--no-color", str(f))
    assert "PL001" in out and "PL010" in out
    _, out, _ = run(capsys, "--no-cache", "--no-color", "--quiet", str(f))
    assert "PL001" not in out and "PL010" in out


def test_oz039_output_file(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = tmp_path / "a.txt"
    f.write_text("TODO fix this.\n")
    out_file = tmp_path / "out" / "r.json"
    code, out, err = run(capsys, "--no-cache", "-f", "json", "-o", str(out_file), str(f))
    assert code == 1 and out == "" and "written" in err
    assert json.loads(out_file.read_text())["summary"]["errors"] == 1


def test_oz039_init_creates_loadable_config_and_never_overwrites(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert run(capsys, "init")[0] == 0
    rc = tmp_path / ".promptlintrc.json"
    cfg = load_config(str(rc))
    assert cfg.extends == ["promptlint:recommended"]
    rc.write_text("{}")
    code, _, err = run(capsys, "init")
    assert code == 2 and "not overwriting" in err and rc.read_text() == "{}"


def test_oz039_init_dir_option(tmp_path, capsys):
    assert run(capsys, "init", "--dir", str(tmp_path / "proj"))[0] == 0
    assert (tmp_path / "proj" / ".promptlintrc.json").is_file()


def test_oz039_lsp_subcommand_calls_server_main(monkeypatch, capsys):
    called = {}
    import promptlint.lsp.server as server
    monkeypatch.setattr(server, "main", lambda argv=None: called.setdefault("argv", argv) is None or 7)
    assert main(["lsp", "--x"]) == 7
    assert called["argv"] == ["--x"]


def test_oz039_plain_path_usage_still_works(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "init").write_text("Summarize the text.\n")
    code, out, _ = run(capsys, "--no-cache", "./init")
    assert code == 0 and "No problems" in out


def test_oz039_watch_relints_on_change_and_stops_cleanly(tmp_path, capsys, monkeypatch):
    import promptlint.cli as cli
    monkeypatch.chdir(tmp_path)
    f = tmp_path / "a.txt"
    f.write_text("Summarize the text.\n")
    state = {"n": 0}

    def fake_sleep(_):
        state["n"] += 1
        if state["n"] == 1:
            f.write_text("TODO fix this.\n" * 3)   # size changes -> detected
        elif state["n"] >= 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", fake_sleep)
    code, out, err = run(capsys, "--watch", "--no-cache", "--no-color", str(f))
    assert code == 0
    assert out.count("No problems") == 1 and "PL010" in out
    assert "watch stopped" in err and "change detected" in err


def test_oz039_watch_rejects_stdin_and_fix(capsys):
    assert run(capsys, "--watch", "--stdin")[0] == 2
    assert run(capsys, "--watch", "--fix", "x.txt")[0] == 2


# ---------------------------------------------------------------- OZ-040
def test_oz040_heuristic_default_and_auto_falls_back(monkeypatch):
    monkeypatch.setitem(sys.modules, "tiktoken", None)  # import raises ImportError
    assert tokens.resolve_tokenizer("heuristic") == "heuristic"
    assert tokens.resolve_tokenizer("auto") == "heuristic"
    with pytest.raises(tokens.TokenizerError):
        tokens.resolve_tokenizer("tiktoken")


def test_oz040_cli_explicit_tiktoken_missing_exit_2(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "tiktoken", None)
    monkeypatch.setattr(tokens, "_encoder", None)
    f = tmp_path / "a.txt"
    f.write_text("hello world")
    code, _, err = run(capsys, "--tokenizer", "tiktoken", str(f))
    assert code == 2 and "tiktoken" in err
    assert run(capsys, "--tokenizer", "auto", "--no-cache", str(f))[0] == 0


def test_oz040_tiktoken_used_when_available(tmp_path, capsys, monkeypatch):
    class Enc:
        def encode(self, text, disallowed_special=()):
            return list(range(7))
    fake = types.ModuleType("tiktoken")
    fake.get_encoding = lambda name: Enc()
    monkeypatch.setitem(sys.modules, "tiktoken", fake)
    monkeypatch.setattr(tokens, "_encoder", None)
    f = tmp_path / "a.txt"
    f.write_text("hello world, this is a longer sentence than seven tokens would suggest.")
    code, out, _ = run(capsys, "--tokenizer", "auto", "--tokens", "--no-cache", "--no-color", str(f))
    assert "~7 tokens" in out
    code, out, _ = run(capsys, "--tokens", "--no-cache", "--no-color", str(f))
    assert "~7 tokens" not in out  # default stays heuristic


def test_oz040_unknown_tokenizer_is_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--tokenizer", "bogus", "x.txt"])
    assert e.value.code == 2
