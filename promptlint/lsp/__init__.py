"""Zero-dependency Language Server for promptlint (OZ-031)."""
from __future__ import annotations

from .server import LanguageServer, main

__all__ = ["LanguageServer", "main"]
