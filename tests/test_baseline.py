"""OZ-037 baseline."""
from __future__ import annotations

import json

import pytest

from promptlint import baseline as bl
from promptlint import lint_text
from promptlint.cli import main
from promptlint.models import FileResult

BAD = "Intro line.\nGive some examples.\nTODO fix this.\nGive some examples.\n"


def _res(text, path="a.txt"):
    return [FileResult(path, lint_text(text, path), 10)], {path: text}


def test_oz037_fingerprint_ignores_line_numbers_and_whitespace():
    r1, t1 = _res(BAD)
    r2, t2 = _res("new first line\nanother\n" + BAD.replace("TODO fix this.", "TODO   fix   this."))
    f1 = {fp for _, fp, _ in bl.compute(r1, t1)}
    f2 = {fp for _, fp, _ in bl.compute(r2, t2)}
    assert f1 == f2 and len(f1) == 3


def test_oz037_identical_lines_get_distinct_occurrence_numbers():
    r, t = _res(BAD)
    entries = [e for _, _, e in bl.compute(r, t) if e["rule"] == "PL001"]
    assert sorted(e["occurrence"] for e in entries) == [0, 1]
    assert len({e["fingerprint"] for e in entries}) == 2


def test_oz037_fingerprint_depends_on_rule_path_and_text():
    a = bl.fingerprint("PL001", "a.txt", "x", 0)
    assert a != bl.fingerprint("PL002", "a.txt", "x", 0)
    assert a != bl.fingerprint("PL001", "b.txt", "x", 0)
    assert a != bl.fingerprint("PL001", "a.txt", "y", 0)
    assert a == bl.fingerprint("PL001", "./a.txt", " x ", 0)


def test_oz037_create_load_apply_roundtrip(tmp_path):
    r, t = _res(BAD)
    f = str(tmp_path / "b.json")
    assert bl.create(f, r, t) == 3
    doc = json.loads((tmp_path / "b.json").read_text())
    assert doc["tool"] == "promptlint" and len(doc["entries"]) == 3
    new, n = bl.apply(r, bl.load(f), t)
    assert n == 3 and not new[0].diagnostics


def test_oz037_new_finding_and_third_duplicate_still_reported(tmp_path):
    r, t = _res(BAD)
    f = str(tmp_path / "b.json")
    bl.create(f, r, t)
    worse = BAD + "Give some examples.\nSome stuff here.\n"
    r2, t2 = _res(worse)
    new, n = bl.apply(r2, bl.load(f), t2)
    assert n == 3 and len(new[0].diagnostics) >= 1
    assert all(d.line >= 5 for d in new[0].diagnostics)


def test_oz037_edited_line_becomes_new(tmp_path):
    r, t = _res(BAD)
    f = str(tmp_path / "b.json")
    bl.create(f, r, t)
    r2, t2 = _res(BAD.replace("TODO fix this.", "TODO fix that."))
    new, n = bl.apply(r2, bl.load(f), t2)
    assert n == 2 and [d.rule_id for d in new[0].diagnostics] == ["PL010"]


@pytest.mark.parametrize("content", ["not json", "[]", '{"entries": 3}', '{"entries": [{"x": 1}]}'])
def test_oz037_invalid_baseline_raises(tmp_path, content):
    p = tmp_path / "b.json"
    p.write_text(content)
    with pytest.raises(bl.BaselineError):
        bl.load(str(p))
    with pytest.raises(bl.BaselineError):
        bl.load(str(tmp_path / "missing.json"))


def test_oz037_cli_create_then_apply_gives_zero_findings(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text(BAD)
    assert main(["--no-cache", "--baseline-create", "base.json", "a.txt"]) == 0
    assert (tmp_path / "base.json").is_file()
    capsys.readouterr()
    code = main(["--no-cache", "--no-color", "--baseline", "base.json", "a.txt"])
    cap = capsys.readouterr()
    assert code == 0 and "No problems" in cap.out and "baselined" in cap.err


def test_oz037_cli_survives_line_shift_and_flags_new_problem(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = tmp_path / "a.txt"
    p.write_text(BAD)
    main(["--no-cache", "--baseline-create", "base.json", "a.txt"])
    p.write_text("Added at the top.\nAnd another.\n" + BAD + "FIXME later.\n")
    capsys.readouterr()
    code = main(["--no-cache", "--no-color", "--baseline", "base.json", "a.txt"])
    out = capsys.readouterr().out
    assert code == 1 and "FIXME" in out and "PL001" not in out


def test_oz037_cli_baseline_errors_exit_2(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("hi\n")
    assert main(["--baseline", "nope.json", "a.txt"]) == 2
    assert main(["--baseline", "x.json", "--baseline-create", "y.json", "a.txt"]) == 2


def test_oz037_works_with_stdin_and_extracted_files(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "p.py").write_text('SYSTEM_PROMPT = """Give some examples. TODO fix this."""\n')
    assert main(["--no-cache", "--baseline-create", "b.json", "p.py"]) == 0
    capsys.readouterr()
    assert main(["--no-cache", "--no-color", "--baseline", "b.json", "p.py"]) == 0
