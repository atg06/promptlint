"""Output formatters (OZ-013)."""
from __future__ import annotations

from typing import Callable, Dict, List

from ..models import FileResult
from .github import format_github
from .html_fmt import format_html
from .json_fmt import format_json
from .sarif import format_sarif
from .stylish import format_stylish

FORMATTERS: Dict[str, Callable[..., str]] = {
    "stylish": format_stylish,
    "json": format_json,
    "sarif": format_sarif,
    "github": format_github,
    "html": format_html,
}


def format_results(name: str, results: List[FileResult], **kwargs) -> str:
    return FORMATTERS[name](results, **kwargs)


__all__ = ["FORMATTERS", "format_results", "format_stylish", "format_json", "format_sarif", "format_github", "format_html"]
