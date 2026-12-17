"""OZ-030: parallel linting and the content-hash cache."""
from __future__ import annotations

import json

from promptlint import Config, lint_paths
from promptlint.cache import LintCache, config_hash
from promptlint.cli import main


def make_files(tmp_path, n=6):
    for i in range(n):
        (tmp_path / ("p%d.txt" % i)).write_text("Use some tips here. TODO fix %d\n" % i)
    return tmp_path


def sig(results):
    return [(r.path, r.tokens, [d.to_dict() for d in r.diagnostics]) for r in results]


def test_oz030_parallel_matches_serial(tmp_path):
    make_files(tmp_path)
    serial = lint_paths([str(tmp_path)], jobs=1)
    parallel = lint_paths([str(tmp_path)], jobs=3)
    auto = lint_paths([str(tmp_path)], jobs=0)
    assert sig(serial) == sig(parallel) == sig(auto)
    assert len(serial) == 6 and all(r.diagnostics for r in serial)


def test_oz030_cache_roundtrip_and_hit(tmp_path, monkeypatch):
    make_files(tmp_path, 3)
    cache = tmp_path / ".promptlintcache"
    first = lint_paths([str(tmp_path)], use_cache=True, cache_path=str(cache))
    doc = json.loads(cache.read_text())
    assert len(doc["files"]) == 3 and doc["version"] == 1
    # a second run must not lint anything: poison the linter to prove it
    import promptlint.linter as linter
    monkeypatch.setattr(linter, "lint_source", lambda *a, **k: (_ for _ in ()).throw(AssertionError("miss")))
    second = lint_paths([str(tmp_path)], use_cache=True, cache_path=str(cache))
    assert sig(first) == sig(second)


def test_oz030_cache_invalidated_by_content_and_config(tmp_path):
    make_files(tmp_path, 2)
    cache = str(tmp_path / ".promptlintcache")
    lint_paths([str(tmp_path)], use_cache=True, cache_path=cache)
    (tmp_path / "p0.txt").write_text("Clean sentence with nothing wrong at all here.\n")
    res = lint_paths([str(tmp_path)], use_cache=True, cache_path=cache)
    assert res[0].diagnostics == [] or all(d.rule_id != "PL010" for d in res[0].diagnostics)
    assert any(d.rule_id == "PL010" for d in res[1].diagnostics)
    cfg = Config.from_dict({"rules": {"PL010": "off"}})
    assert config_hash(cfg) != config_hash(Config())
    res = lint_paths([str(tmp_path)], cfg, use_cache=True, cache_path=cache)
    assert not any(d.rule_id == "PL010" for r in res for d in r.diagnostics)


def test_oz030_cache_survives_corruption_and_off_by_default(tmp_path):
    make_files(tmp_path, 2)
    cache = tmp_path / ".promptlintcache"
    cache.write_text("{not json")
    res = lint_paths([str(tmp_path)], use_cache=True, cache_path=str(cache))
    assert len(res) == 2 and json.loads(cache.read_text())["files"]
    cache.unlink()
    lint_paths([str(tmp_path)])
    assert not cache.exists()
    assert LintCache(str(tmp_path / "none"), "k").entries == {}


def test_oz030_cache_keeps_extracted_python_positions(tmp_path):
    f = tmp_path / "app.py"
    f.write_text('SYSTEM_PROMPT = "Use some tips when you answer users"\n')
    cache = str(tmp_path / "c.json")
    a = lint_paths([str(f)], use_cache=True, cache_path=cache)
    b = lint_paths([str(f)], use_cache=True, cache_path=cache)
    assert sig(a) == sig(b) and a[0].diagnostics[0].column == 22


def test_oz030_cli_jobs_and_no_cache(tmp_path, monkeypatch, capsys):
    make_files(tmp_path, 3)
    monkeypatch.chdir(tmp_path)
    assert main(["--no-color", "--jobs", "2", "."]) == 1
    assert (tmp_path / ".promptlintcache").exists()
    (tmp_path / ".promptlintcache").unlink()
    assert main(["--no-color", "--no-cache", "--jobs", "0", "."]) == 1
    assert not (tmp_path / ".promptlintcache").exists()
    assert main(["--jobs", "-1", "."]) == 2
