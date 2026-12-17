"""JSON-RPC 2.0 / LSP stdio server (OZ-031). Standard library only."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from .. import __version__
from ..config import Config, ConfigError, load_config
from ..linter import lint_text
from ..models import Diagnostic, Severity
from ..rules import get_rule

REPO_URL = "https://github.com/atg06/promptlint"
DOCS_URL = REPO_URL + "/blob/main/docs/rules.md"

_SEVERITY = {Severity.ERROR: 1, Severity.WARNING: 2, Severity.INFO: 3}


# ---------------------------------------------------------------- conversions
def _utf16_len(s: str) -> int:
    return sum(2 if ord(c) > 0xFFFF else 1 for c in s)


def _from_utf16(line: str, units: int) -> int:
    """UTF-16 offset within ``line`` -> code point index (clamped)."""
    n = 0
    for i, c in enumerate(line):
        if n >= units:
            return i
        n += 2 if ord(c) > 0xFFFF else 1
    return len(line)


def split_lines(text: str) -> List[str]:
    return [ln[:-1] if ln.endswith("\r") else ln for ln in text.split("\n")]


def to_lsp_position(lines: List[str], line: int, column: int) -> Dict[str, int]:
    """promptlint 1-based (line, column in code points) -> LSP 0-based UTF-16 position."""
    li = max(0, min(line - 1, len(lines) - 1))
    text = lines[li] if lines else ""
    col = max(0, min(column - 1, len(text)))
    return {"line": li, "character": _utf16_len(text[:col])}


def from_lsp_position(lines: List[str], line: int, character: int) -> Tuple[int, int]:
    """LSP position -> promptlint 1-based (line, column)."""
    li = max(0, min(line, len(lines) - 1))
    return li + 1, _from_utf16(lines[li] if lines else "", character) + 1


def offset_to_lsp(text: str, offset: int) -> Dict[str, int]:
    offset = max(0, min(offset, len(text)))
    head = text[:offset]
    line = head.count("\n")
    last = head.rsplit("\n", 1)[-1]
    if last.endswith("\r"):
        pass  # offset sits after a bare \r; keep as is
    return {"line": line, "character": _utf16_len(last)}


def diagnostic_to_lsp(d: Diagnostic, lines: List[str]) -> Dict[str, Any]:
    rng = {"start": to_lsp_position(lines, d.line, d.column),
           "end": to_lsp_position(lines, d.end_line, d.end_column)}
    out: Dict[str, Any] = {
        "range": rng,
        "severity": _SEVERITY.get(d.severity, 2),
        "code": d.rule_id,
        "codeDescription": {"href": "%s#%s" % (DOCS_URL, d.rule_id.lower())},
        "source": "promptlint",
        "message": d.message + (("\nHint: " + d.fix_hint) if d.fix_hint else ""),
        "data": {"rule_id": d.rule_id},
    }
    return out


def _pos_key(p: Dict[str, int]) -> Tuple[int, int]:
    return p["line"], p["character"]


def range_contains(rng: Dict[str, Any], pos: Dict[str, int]) -> bool:
    return _pos_key(rng["start"]) <= _pos_key(pos) <= _pos_key(rng["end"])


def ranges_overlap(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return _pos_key(a["start"]) <= _pos_key(b["end"]) and _pos_key(b["start"]) <= _pos_key(a["end"])


def explain_text(rule_id: str) -> Optional[str]:
    rule = get_rule(rule_id)
    if rule is None:
        return None
    parts = ["**%s** `%s` (%s)" % (rule.id, rule.name, rule.default_severity.value), "", rule.description]
    if rule.rationale:
        parts += ["", "**Why it matters:** " + rule.rationale]
    if rule.bad:
        parts += ["", "Bad:", "```", rule.bad, "```"]
    if rule.good:
        parts += ["", "Good:", "```", rule.good, "```"]
    return "\n".join(parts)


def uri_to_path(uri: str) -> Optional[Path]:
    p = urlparse(uri)
    if p.scheme != "file":
        return None
    path = url2pathname(unquote(p.path))
    if p.netloc and p.netloc != "localhost":
        path = "//" + p.netloc + path
    return Path(path)


# --------------------------------------------------------------------- server
class LanguageServer:
    def __init__(self, stdin: Optional[BinaryIO] = None, stdout: Optional[BinaryIO] = None) -> None:
        self._in = stdin if stdin is not None else sys.stdin.buffer
        self._out = stdout if stdout is not None else sys.stdout.buffer
        self.docs: Dict[str, str] = {}
        self.versions: Dict[str, Optional[int]] = {}
        self.diags: Dict[str, List[Diagnostic]] = {}
        self.root: Optional[Path] = None
        self.config: Config = Config()
        self.shutdown_requested = False
        self.exit_code: Optional[int] = None

    # ---- transport
    def read_message(self) -> Optional[Dict[str, Any]]:
        length = None
        while True:
            line = self._in.readline()
            if not line:
                return None
            line = line.strip()
            if not line:
                if length is None:
                    continue
                break
            if b":" in line:
                k, v = line.split(b":", 1)
                if k.strip().lower() == b"content-length":
                    try:
                        length = int(v.strip())
                    except ValueError:
                        length = None
        body = self._in.read(length)
        if len(body) < length:
            return None
        try:
            return json.loads(body.decode("utf-8"))
        except ValueError:
            return {"jsonrpc": "2.0", "id": None, "_parse_error": True}

    def send(self, msg: Dict[str, Any]) -> None:
        msg = dict(msg, jsonrpc="2.0")
        body = json.dumps(msg, ensure_ascii=False).encode("utf-8")
        self._out.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        self._out.flush()

    def respond(self, req_id: Any, result: Any) -> None:
        self.send({"id": req_id, "result": result})

    def respond_error(self, req_id: Any, code: int, message: str) -> None:
        self.send({"id": req_id, "error": {"code": code, "message": message}})

    def notify(self, method: str, params: Any) -> None:
        self.send({"method": method, "params": params})

    # ---- loop
    def serve(self) -> int:
        while self.exit_code is None:
            msg = self.read_message()
            if msg is None:
                return 0 if self.shutdown_requested else 1
            self.handle(msg)
        return self.exit_code

    def handle(self, msg: Dict[str, Any]) -> None:
        if msg.get("_parse_error"):
            self.respond_error(None, -32700, "Parse error")
            return
        method = msg.get("method")
        if method is None:
            return  # a response to a request we never sent
        req_id = msg.get("id")
        is_request = "id" in msg
        params = msg.get("params") or {}
        if self.shutdown_requested and method not in ("exit",) and is_request:
            self.respond_error(req_id, -32600, "Server is shutting down")
            return
        handler = getattr(self, "on_" + method.replace("/", "_").replace("$_", "dollar_"), None)
        if handler is None:
            if is_request:
                self.respond_error(req_id, -32601, "Method not found: %s" % method)
            return
        try:
            result = handler(params)
        except Exception as exc:  # never crash the server on one bad message
            if is_request:
                self.respond_error(req_id, -32603, "Internal error: %s" % exc)
            return
        if is_request:
            self.respond(req_id, result)

    # ---- lifecycle
    def on_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        root = params.get("rootUri")
        if root:
            self.root = uri_to_path(root)
        elif params.get("rootPath"):
            self.root = Path(params["rootPath"])
        else:
            folders = params.get("workspaceFolders") or []
            if folders:
                self.root = uri_to_path(folders[0].get("uri", ""))
        self._load_config()
        return {
            "capabilities": {
                "textDocumentSync": {"openClose": True, "change": 1, "save": {"includeText": True}},
                "codeActionProvider": {"codeActionKinds": ["quickfix"]},
                "hoverProvider": True,
            },
            "serverInfo": {"name": "promptlint", "version": __version__},
        }

    def on_initialized(self, params: Any) -> None:
        return None

    def on_shutdown(self, params: Any) -> None:
        self.shutdown_requested = True
        return None

    def on_exit(self, params: Any) -> None:
        self.exit_code = 0 if self.shutdown_requested else 1

    def on_workspace_didChangeConfiguration(self, params: Any) -> None:
        self._reload_all()

    def on_workspace_didChangeWatchedFiles(self, params: Any) -> None:
        self._reload_all()

    def _load_config(self) -> None:
        try:
            self.config = load_config(None, self.root) if self.root else Config()
        except ConfigError as exc:
            self.config = Config()
            self.notify("window/logMessage", {"type": 1, "message": "promptlint: config error: %s" % exc})

    def _reload_all(self) -> None:
        self._load_config()
        for uri in list(self.docs):
            self.publish(uri)

    # ---- documents
    def on_textDocument_didOpen(self, params: Dict[str, Any]) -> None:
        td = params["textDocument"]
        self.docs[td["uri"]] = td.get("text", "")
        self.versions[td["uri"]] = td.get("version")
        self.publish(td["uri"])

    def on_textDocument_didChange(self, params: Dict[str, Any]) -> None:
        td = params["textDocument"]
        changes = params.get("contentChanges") or []
        if changes:
            self.docs[td["uri"]] = changes[-1].get("text", "")  # full sync
        self.versions[td["uri"]] = td.get("version")
        self.publish(td["uri"])

    def on_textDocument_didSave(self, params: Dict[str, Any]) -> None:
        uri = params["textDocument"]["uri"]
        if params.get("text") is not None:
            self.docs[uri] = params["text"]
        if uri in self.docs:
            self.publish(uri)

    def on_textDocument_didClose(self, params: Dict[str, Any]) -> None:
        uri = params["textDocument"]["uri"]
        self.docs.pop(uri, None)
        self.versions.pop(uri, None)
        self.diags.pop(uri, None)
        self.notify("textDocument/publishDiagnostics", {"uri": uri, "diagnostics": []})

    def publish(self, uri: str) -> None:
        text = self.docs.get(uri, "")
        try:
            found = lint_text(text, uri, self.config)
        except Exception as exc:
            self.notify("window/logMessage", {"type": 1, "message": "promptlint: lint failed: %s" % exc})
            found = []
        self.diags[uri] = found
        lines = split_lines(text)
        params: Dict[str, Any] = {"uri": uri, "diagnostics": [diagnostic_to_lsp(d, lines) for d in found]}
        if self.versions.get(uri) is not None:
            params["version"] = self.versions[uri]
        self.notify("textDocument/publishDiagnostics", params)

    # ---- features
    def on_textDocument_codeAction(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        uri = params["textDocument"]["uri"]
        text = self.docs.get(uri)
        if text is None:
            return []
        lines = split_lines(text)
        rng = params["range"]
        actions: List[Dict[str, Any]] = []
        for d in self.diags.get(uri, []):
            fix = getattr(d, "fix", None)
            edits = getattr(fix, "edits", None) if fix is not None else None
            if not edits:
                continue
            ld = diagnostic_to_lsp(d, lines)
            if not ranges_overlap(ld["range"], rng):
                continue
            text_edits = []
            for e in edits:
                text_edits.append({
                    "range": {"start": offset_to_lsp(text, e.start_offset),
                              "end": offset_to_lsp(text, e.end_offset)},
                    "newText": e.replacement,
                })
            title = getattr(fix, "description", None) or getattr(fix, "title", None) \
                or "Fix %s" % d.rule_id
            actions.append({
                "title": title, "kind": "quickfix", "diagnostics": [ld], "isPreferred": True,
                "edit": {"changes": {uri: text_edits}},
            })
        return actions

    def on_textDocument_hover(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        uri = params["textDocument"]["uri"]
        text = self.docs.get(uri)
        if text is None:
            return None
        lines = split_lines(text)
        pos = params["position"]
        for d in self.diags.get(uri, []):
            ld = diagnostic_to_lsp(d, lines)
            start, end = _pos_key(ld["range"]["start"]), _pos_key(ld["range"]["end"])
            if start <= _pos_key(pos) < max(end, (start[0], start[1] + 1)):
                body = explain_text(d.rule_id)
                if body:
                    return {"contents": {"kind": "markdown", "value": body}, "range": ld["range"]}
        return None


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help"):
        print("promptlint language server (LSP over stdio). Usage: python -m promptlint.lsp")
        return 0
    if args and args[0] in ("--version", "-V"):
        print("promptlint-lsp %s" % __version__)
        return 0
    return LanguageServer().serve()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
