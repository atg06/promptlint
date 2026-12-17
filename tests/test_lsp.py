"""OZ-031 LSP server tests: real stdio framing + conversion unit tests."""
import io
import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from promptlint.lsp import server as srv
from promptlint.models import Diagnostic, Severity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD = "You are a helpful assistant. Write some stuff and be brief.\nALWAYS ANSWER IN ALL CAPS NOW!!!\n"


def frame(obj):
    body = json.dumps(obj).encode("utf-8")
    return b"Content-Length: %d\r\n\r\n" % len(body) + body


class Client:
    def __init__(self, cwd):
        env = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))
        self.p = subprocess.Popen([sys.executable, "-m", "promptlint.lsp"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(cwd), env=env)
        self.n = 0

    def send(self, obj):
        self.p.stdin.write(frame(obj))
        self.p.stdin.flush()

    def request(self, method, params):
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        return self.n

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def read(self):
        length = None
        while True:
            line = self.p.stdout.readline()
            assert line, "server closed stdout: %r" % self.p.stderr.read()
            line = line.strip()
            if not line:
                break
            k, v = line.split(b":", 1)
            if k.lower() == b"content-length":
                length = int(v)
        return json.loads(self.p.stdout.read(length))

    def read_until(self, pred):
        while True:
            m = self.read()
            if pred(m):
                return m


def test_oz031_session(tmp_path):
    c = Client(tmp_path)
    try:
        rid = c.request("initialize", {"processId": None, "rootUri": tmp_path.as_uri(), "capabilities": {}})
        init = c.read_until(lambda m: m.get("id") == rid)
        caps = init["result"]["capabilities"]
        assert caps["hoverProvider"] is True
        assert caps["codeActionProvider"]
        assert caps["textDocumentSync"]["change"] == 1
        c.notify("initialized", {})
        uri = (tmp_path / "a.prompt").as_uri()
        c.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "prompt",
                                                           "version": 1, "text": BAD}})
        pub = c.read_until(lambda m: m.get("method") == "textDocument/publishDiagnostics")
        diags = pub["params"]["diagnostics"]
        assert pub["params"]["uri"] == uri and diags
        d = diags[0]
        assert d["source"] == "promptlint"
        assert d["code"].startswith("PL")
        assert d["codeDescription"]["href"].startswith("https://github.com/atg06/promptlint")
        assert d["range"]["start"]["line"] >= 0

        pos = d["range"]["start"]
        rid = c.request("textDocument/hover", {"textDocument": {"uri": uri}, "position": pos})
        hov = c.read_until(lambda m: m.get("id") == rid)
        assert d["code"] in hov["result"]["contents"]["value"]

        rid = c.request("textDocument/codeAction", {"textDocument": {"uri": uri}, "range": d["range"],
                                                    "context": {"diagnostics": [d]}})
        assert c.read_until(lambda m: m.get("id") == rid)["result"] == []  # no fix attr yet

        c.notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 2},
                                            "contentChanges": [{"text": "Respond with JSON only.\n"}]})
        pub2 = c.read_until(lambda m: m.get("method") == "textDocument/publishDiagnostics")
        assert pub2["params"]["version"] == 2
        assert len(pub2["params"]["diagnostics"]) < len(diags)

        c.notify("textDocument/didClose", {"textDocument": {"uri": uri}})
        pub3 = c.read_until(lambda m: m.get("method") == "textDocument/publishDiagnostics")
        assert pub3["params"]["diagnostics"] == []

        rid = c.request("unknown/method", {})
        assert c.read_until(lambda m: m.get("id") == rid)["error"]["code"] == -32601
        rid = c.request("shutdown", None)
        assert c.read_until(lambda m: m.get("id") == rid)["result"] is None
        c.notify("exit", None)
        assert c.p.wait(timeout=10) == 0
    finally:
        if c.p.poll() is None:
            c.p.kill()
        for f in (c.p.stdin, c.p.stdout, c.p.stderr):
            f.close()


def test_oz031_workspace_config(tmp_path):
    (tmp_path / ".promptlintrc.json").write_text(json.dumps({"rules": {"PL001": "off"}}))
    s = srv.LanguageServer(io.BytesIO(b""), io.BytesIO())
    s.on_initialize({"rootUri": tmp_path.as_uri()})
    assert s.config.setting("PL001").enabled is False


def test_oz031_exit_without_shutdown_is_error():
    s = srv.LanguageServer(io.BytesIO(b""), io.BytesIO())
    s.on_exit(None)
    assert s.exit_code == 1


def test_oz031_framing_roundtrip_and_bad_json():
    out = io.BytesIO()
    s = srv.LanguageServer(io.BytesIO(frame({"jsonrpc": "2.0", "id": 1, "method": "x"})
                                      + b"Content-Length: 3\r\n\r\n{{{"), out)
    assert s.read_message()["method"] == "x"
    assert s.read_message()["_parse_error"] is True
    assert s.read_message() is None
    s.respond(7, {"ok": "é"})
    raw = out.getvalue()
    head, body = raw.split(b"\r\n\r\n", 1)
    assert int(head.split(b":")[1]) == len(body)


def test_oz031_position_conversion_utf16():
    lines = srv.split_lines("a😀b\r\nxyz")
    assert srv.to_lsp_position(lines, 1, 1) == {"line": 0, "character": 0}
    assert srv.to_lsp_position(lines, 1, 3) == {"line": 0, "character": 3}  # after emoji = 2 units
    assert srv.to_lsp_position(lines, 2, 2) == {"line": 1, "character": 1}
    assert srv.to_lsp_position(lines, 9, 99) == {"line": 1, "character": 3}  # clamped
    assert srv.from_lsp_position(lines, 0, 3) == (1, 3)
    assert srv.offset_to_lsp("ab\ncd", 4) == {"line": 1, "character": 1}


def test_oz031_diagnostic_conversion():
    d = Diagnostic("PL008", "shouting", Severity.ERROR, 2, 1, 2, 5, "lower it")
    out = srv.diagnostic_to_lsp(d, ["x", "ABCD"])
    assert out["severity"] == 1
    assert out["range"] == {"start": {"line": 1, "character": 0}, "end": {"line": 1, "character": 4}}
    assert out["codeDescription"]["href"].endswith("docs/rules.md#pl008")
    assert "lower it" in out["message"]


def test_oz031_code_action_with_fix(monkeypatch):
    text = "Do some stuff\n"
    out = io.BytesIO()
    s = srv.LanguageServer(io.BytesIO(b""), out)
    s.on_initialize({})
    uri = "file:///t.prompt"
    s.on_textDocument_didOpen({"textDocument": {"uri": uri, "text": text, "version": 1}})
    d = Diagnostic("PL001", "vague", Severity.WARNING, 1, 4, 1, 14)
    d.fix = SimpleNamespace(description="Replace", edits=[
        SimpleNamespace(start_offset=3, end_offset=13, replacement="one thing")])
    s.diags[uri] = [d]
    rng = {"start": {"line": 0, "character": 4}, "end": {"line": 0, "character": 5}}
    acts = s.on_textDocument_codeAction({"textDocument": {"uri": uri}, "range": rng})
    assert len(acts) == 1
    edit = acts[0]["edit"]["changes"][uri][0]
    assert edit["newText"] == "one thing"
    assert edit["range"]["start"] == {"line": 0, "character": 3}
    assert edit["range"]["end"] == {"line": 0, "character": 13}
    far = {"start": {"line": 5, "character": 0}, "end": {"line": 5, "character": 1}}
    assert s.on_textDocument_codeAction({"textDocument": {"uri": uri}, "range": far}) == []
