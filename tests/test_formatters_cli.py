"""OZ-013 formatters and OZ-014 CLI."""
from __future__ import annotations

import io
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from promptlint import lint_text
from promptlint.cli import main
from promptlint.formatters import format_results
from promptlint.formatters.stylish import should_color
from promptlint.models import FileResult

ROOT = Path(__file__).resolve().parent.parent
BAD = "Give some examples.\nTODO fix this.\n"


def _results(text=BAD):
    return [FileResult("a.txt", lint_text(text, "a.txt"), 5)]


def test_oz013_stylish_plain_has_no_ansi_and_positions():
    out = format_results("stylish", _results(), color=False)
    assert "\033" not in out and "1:6" in out and "PL001" in out and "problems" in out


def test_oz013_stylish_color_emits_ansi():
    assert "\033[" in format_results("stylish", _results(), color=True)


def test_oz013_should_color_respects_no_color_and_tty():
    class TTY:
        def isatty(self): return True
    assert should_color(TTY(), {}) is True
    assert should_color(TTY(), {"NO_COLOR": "1"}) is False
    assert should_color(io.StringIO(), {}) is False


def test_oz013_json_valid_and_summary():
    doc = json.loads(format_results("json", _results()))
    assert doc["summary"]["files"] == 1 and doc["summary"]["errors"] == 1
    assert doc["results"][0]["diagnostics"][0]["rule_id"] == "PL001"
    assert doc["results"][0]["tokens"] == 5


def test_oz013_sarif_structure():
    doc = json.loads(format_results("sarif", _results()))
    assert doc["version"] == "2.1.0" and doc["$schema"].endswith("sarif-2.1.0.json")
    run = doc["runs"][0]
    assert len(run["tool"]["driver"]["rules"]) == 20
    r = run["results"][0]
    assert r["ruleId"] == "PL001" and r["level"] == "warning"
    loc = r["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"]["uri"] == "a.txt" and loc["region"]["startLine"] == 1
    assert run["tool"]["driver"]["rules"][r["ruleIndex"]]["id"] == "PL001"


def test_oz013_github_annotations_and_escaping():
    out = format_results("github", _results()).splitlines()
    assert out[0].startswith("::warning file=a.txt,line=1,col=6,")
    assert any(l.startswith("::error ") for l in out)
    esc = format_results("github", [FileResult("a,b:c.txt", lint_text("TODO", "x"), 1)])
    assert "file=a%2Cb%3Ac.txt" in esc


def test_oz013_github_info_is_notice():
    out = format_results("github", [FileResult("a", lint_text("Stop!!!", "a"), 1)])
    assert out.startswith("::notice ")


# ---- CLI -------------------------------------------------------------------------------
def test_oz014_exit_0_on_clean(tmp_path, capsys):
    f = tmp_path / "ok.txt"
    f.write_text("Be kind.\n")
    assert main([str(f)]) == 0
    assert "No problems" in capsys.readouterr().out


def test_oz014_exit_1_on_error(tmp_path, capsys):
    f = tmp_path / "bad.txt"
    f.write_text("TODO\n")
    assert main([str(f)]) == 1


def test_oz014_warnings_only_exit_0_and_max_warnings_1(tmp_path):
    f = tmp_path / "w.txt"
    f.write_text("Some.\n")
    assert main([str(f)]) == 0
    assert main([str(f), "--max-warnings", "0"]) == 1
    assert main([str(f), "--max-warnings", "1"]) == 0


def test_oz014_exit_2_usage_errors(tmp_path, capsys):
    assert main([]) == 2
    assert main([str(tmp_path / "missing.txt")]) == 2
    assert main(["--explain", "PL999"]) == 2
    with pytest.raises(SystemExit) as e:
        main(["--format", "nope", "x"])
    assert e.value.code == 2
    bad = tmp_path / "c.json"
    bad.write_text("{not json")
    (tmp_path / "x.txt").write_text("hi")
    assert main([str(tmp_path / "x.txt"), "--config", str(bad)]) == 2


def test_oz014_list_rules_and_explain(capsys):
    assert main(["--list-rules"]) == 0
    out = capsys.readouterr().out
    assert all(("PL%03d" % i) in out for i in range(1, 11))
    assert main(["--explain", "PL004"]) == 0
    out = capsys.readouterr().out
    assert "unsafe-interpolation" in out and "Bad:" in out and "Good:" in out and "min_preceding_words" in out
    assert main(["--explain", "unsafe-interpolation"]) == 0


def test_oz014_stdin(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("TODO\n"))
    assert main(["--stdin", "--format", "json", "--stdin-filename", "p.txt"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["results"][0]["file"] == "p.txt"


def test_oz014_formats_valid_on_examples(capsys):
    assert main([str(ROOT / "examples"), "--format", "json"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["summary"]["files"] == 6
    main([str(ROOT / "examples"), "--format", "sarif"])
    assert json.loads(capsys.readouterr().out)["version"] == "2.1.0"
    main([str(ROOT / "examples"), "--format", "github"])
    assert re.match(r"::(error|warning|notice) file=", capsys.readouterr().out)


def test_oz014_tokens_flag(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text("Be kind.\n")
    main([str(f), "--tokens", "--no-color"])
    assert "tokens" in capsys.readouterr().out


def test_oz014_config_discovery_from_cwd(tmp_path, monkeypatch):
    (tmp_path / ".promptlintrc.json").write_text('{"rules": {"PL010": "off"}}')
    (tmp_path / "a.txt").write_text("TODO\n")
    monkeypatch.chdir(tmp_path)
    assert main(["a.txt"]) == 0


def test_oz014_python_dash_m_and_clean_example():
    p = subprocess.run([sys.executable, "-m", "promptlint", "examples/clean.prompt", "--no-color"],
                       cwd=str(ROOT), capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    p = subprocess.run([sys.executable, "-m", "promptlint", "examples/", "--format", "json"],
                       cwd=str(ROOT), capture_output=True, text=True)
    assert p.returncode == 1 and json.loads(p.stdout)["summary"]["files"] == 6


def test_oz014_examples_trigger_expected_rules(capsys):
    main([str(ROOT / "examples"), "--format", "json"])
    doc = json.loads(capsys.readouterr().out)
    by = {Path(r["file"]).name: {d["rule_id"] for d in r["diagnostics"]} for r in doc["results"]}
    assert by["clean.prompt"] == set()
    assert "PL004" in by["injection.j2"]
    assert {"PL001", "PL002"} <= by["vague-and-conflicting.txt"]
    assert {"PL007", "PL008", "PL009", "PL010"} <= by["sloppy.yaml"]


def test_oz014_docs_cover_every_rule():
    from promptlint.rules import ALL_RULES
    doc = (ROOT / "docs" / "rules.md").read_text(encoding="utf-8")
    for r in ALL_RULES:
        assert "## %s %s" % (r.id, r.name) in doc
