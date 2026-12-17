"""Prompt extractors (OZ-028): cut prompt text out of source files with a source map.

``extract_segments(path, text)`` returns ``None`` for files that should be linted as plain text
(.txt, .md without frontmatter, ...) or a list of :class:`Segment` for structured files
(.py, .yaml/.yml, .json, .md with frontmatter, .ipynb, .ts/.js and friends). Every segment maps
each character back to its line/column in the original file (``Segment.remap``).
"""
from __future__ import annotations

from typing import List, Optional

from ._base import ExtractError, Segment, Source, is_prompt_name
from .documents import extract_ipynb, extract_json, extract_markdown, extract_yaml
from .js_ts import extract_js
from .python_ast import extract_python

__all__ = ["Segment", "Source", "ExtractError", "extract_segments", "EXTRACT_EXTENSIONS",
           "extract_python", "extract_yaml", "extract_json", "extract_markdown", "extract_ipynb",
           "extract_js", "is_prompt_name"]

# Extensions that go through an extractor. .md is special: plain text unless it has frontmatter.
EXTRACT_EXTENSIONS = {".py", ".pyi", ".yaml", ".yml", ".json", ".ipynb", ".md",
                      ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
# Of these, the ones that are never scanned as prompts by default (explicit path or `include` only).
CODE_EXTENSIONS = {".py", ".pyi", ".ipynb", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}


def extract_segments(path: str, text: str) -> Optional[List[Segment]]:
    ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    try:
        if ext in (".py", ".pyi"):
            return extract_python(text)
        if ext in (".yaml", ".yml"):
            return extract_yaml(text)
        if ext == ".json":
            return extract_json(text)
        if ext == ".ipynb":
            return extract_ipynb(text)
        if ext == ".md":
            return extract_markdown(text)
        if ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
            return extract_js(text)
    except ExtractError:
        return None  # unparsable structured file: fall back to plain-text linting
    except RecursionError:
        return None
    return None
