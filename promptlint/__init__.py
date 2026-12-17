"""promptlint: ESLint for LLM prompts. Zero dependencies, offline."""
from __future__ import annotations

__version__ = "1.0.0"

from .config import Config, ConfigError, load_config
from .linter import lint_paths, lint_text
from .models import Diagnostic, FileResult, Prompt, Severity

__all__ = [
    "__version__", "Config", "ConfigError", "load_config", "lint_paths", "lint_text",
    "Diagnostic", "FileResult", "Prompt", "Severity",
]
