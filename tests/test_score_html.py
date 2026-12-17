"""OZ-038 quality score and HTML report."""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser

import pytest

from promptlint import lint_text
from promptlint.cli import main
from promptlint.formatters import format_results
from promptlint.models import Diagnostic, FileResult, Severity
from promptlint.score import compute_score, score_file, score_results

BAD = "Give some examples.\nTODO fix this.\n"


def _d(sev):
    return Diagnostic("PLX", "m", sev, 1, 1, 1, 2)


def test_oz038_score_bounds_and_monotonicity():
    assert compute_score(0, 0, 0, 500) == 100
    s = [compute_score(0, 0, 1, 100), compute_score(0, 1, 0, 100), compute_score(1, 0, 0, 100)]
    assert s[0] > s[1] > s[2] and all(0 <= x <= 99 for x in s)
    assert compute_score(50, 50, 50, 10) >= 0
    assert compute_score(0, 0, 1, 10 ** 9) == 99          # any finding keeps it below 100


def test_oz038_score_is_normalised_by_tokens():
    assert compute_score(0, 1, 0, 2000) > compute_score(0, 1, 0, 200) > compute_score(0, 1, 0, 100)
    assert compute_score(0, 1, 0, 10) == compute_score(0, 1, 0, 100)   # floor on tiny prompts


def test_oz038_docstring_documents_formula():
    import promptlint.score as sc
    assert "exp(" in sc.__doc__ and "errors" in sc.__doc__


def test_oz038_per_file_and_total_are_token_weighted():
    clean = FileResult("clean.txt", [], 1000)
    bad = FileResult("bad.txt", [_d(Severity.ERROR)], 100)
    total, files = score_results([clean, bad])
    by = {f.path: f for f in files}
    assert by["clean.txt"].score == 100 and by["bad.txt"].score < 60
    assert by["bad.txt"].score < total < 100
    assert score_results([])[0] == 100


def test_oz038_cli_score_and_min_score_gate(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("Give some examples. Respond in JSON.\n")   # one warning only
    assert main(["--no-cache", "--no-color", "--score", "a.txt"]) == 0
    out = capsys.readouterr().out
    assert "Quality score" in out and "TOTAL" in out
    total = int(re.search(r"(\d+)/100  TOTAL", out).group(1))
    assert main(["--no-cache", "--min-score", str(total), "a.txt"]) == 0
    capsys.readouterr()
    assert main(["--no-cache", "--min-score", str(total + 1), "a.txt"]) == 1
    assert "below --min-score" in capsys.readouterr().err
    assert main(["--min-score", "101", "a.txt"]) == 2


def test_oz038_json_includes_score_only_when_asked(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text(BAD)
    main(["--no-cache", "-f", "json", "a.txt"])
    assert "score" not in json.loads(capsys.readouterr().out)["summary"]
    main(["--no-cache", "-f", "json", "--score", "a.txt"])
    doc = json.loads(capsys.readouterr().out)
    assert doc["summary"]["score"] == doc["results"][0]["score"] or isinstance(doc["summary"]["score"], int)


def test_oz038_quiet_does_not_inflate_score(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("Give some examples. Respond in JSON.\n")
    main(["--no-cache", "--no-color", "--score", "a.txt"])
    a = re.search(r"(\d+)/100  TOTAL", capsys.readouterr().out).group(1)
    main(["--no-cache", "--no-color", "--score", "--quiet", "a.txt"])
    assert re.search(r"(\d+)/100  TOTAL", capsys.readouterr().out).group(1) == a


class _Check(HTMLParser):
    VOID = {"meta", "br", "circle", "rect", "link", "input"}

    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.tags, self.attrs = [], 0, [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(attrs)
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in ("circle", "rect"):
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors += 1


def _html(results=None, **kw):
    results = results or [FileResult("a.txt", lint_text(BAD, "a.txt"), 12), FileResult("ok.txt", [], 30)]
    return format_results("html", results, texts={"a.txt": BAD}, **kw)


def test_oz038_html_is_wellformed_and_self_contained():
    out = _html()
    chk = _Check()
    chk.feed(out)
    assert chk.errors == 0 and not chk.stack
    assert out.startswith("<!DOCTYPE html>")
    assert not re.search(r"(src|href)\s*=\s*[\"']?(https?:)?//", out)
    assert "<link" not in out and "@import" not in out and "url(" not in out
    assert "<script src" not in out and "<img" not in out
    assert "default-src 'none'" in out


def test_oz038_html_has_theme_score_cards_chart_filter_and_snippets():
    out = _html()
    assert "prefers-color-scheme:dark" in out and 'data-theme' in out and 'id="theme"' in out
    assert out.count('<details class="file"') == 2 and "No problems found." in out
    assert '<svg viewBox' in out and 'class="bar"' in out and 'data-rule="PL001"' in out
    assert 'class="chip"' in out and 'data-key="r:PL001"' in out and 'data-key="s:warning"' in out
    assert "<mark>some</mark>" in out and "Give " in out
    assert re.search(r"Quality score</div><div class=\"big [^\"]+\">\d+/100", out)


def test_oz038_html_escapes_untrusted_text():
    evil = "<script>alert(1)</script> TODO fix\n"
    r = [FileResult("<b>x</b>.txt", lint_text(evil, "x.txt"), 5)]
    out = format_results("html", r, texts={"<b>x</b>.txt": evil})
    assert "<script>alert(1)</script>" not in out and "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert "<b>x</b>.txt" not in out


def test_oz038_html_empty_and_clean():
    out = format_results("html", [])
    assert "No files were linted" in out
    assert "No findings." in _html([FileResult("ok.txt", [], 10)])


def test_oz038_cli_html_to_file_has_all_files(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text(BAD)
    (tmp_path / "b.txt").write_text("Summarize the report.\n")
    out = tmp_path / "r.html"
    code = main(["--no-cache", "-f", "html", "-o", str(out), "."])
    assert code == 1 and out.is_file()
    html = out.read_text(encoding="utf-8")
    assert "a.txt" in html and "b.txt" in html and "TODO" in html


def test_oz038_html_reads_source_lines_from_disk(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text(BAD)
    main(["--no-cache", "-f", "html", "a.txt"])
    assert "<mark>TODO</mark>" in capsys.readouterr().out
