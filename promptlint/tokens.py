"""Token counting (OZ-040).

``estimate_tokens`` is the dependency-free heuristic by default. With ``tiktoken`` installed an
exact count can be selected: ``resolve_tokenizer("auto"|"tiktoken"|"heuristic")`` validates a
request (``auto`` degrades to the heuristic when tiktoken or its encoding data is unavailable;
an explicit ``tiktoken`` request raises :class:`TokenizerError`). ``use(name)`` selects the
tokenizer used by :func:`estimate_tokens` in the current process; ``lint_text`` calls it from
``Config.tokenizer`` so worker processes behave like the parent.
"""
from __future__ import annotations

import math
import re
from typing import Any, Optional

_WORD = re.compile(r"\w+|[^\w\s]")
ENCODING = "cl100k_base"
CHOICES = ("auto", "tiktoken", "heuristic")

_current = "heuristic"
_encoder: Any = None
_encoder_failed = False


class TokenizerError(Exception):
    """An explicitly requested tokenizer is not available (the CLI maps it to exit code 2)."""


def heuristic_tokens(text: str) -> int:
    """Blend of chars/4 and a word/punctuation based estimate. Heuristic only."""
    if not text:
        return 0
    by_chars = len(text) / 4.0
    by_words = len(_WORD.findall(text)) * 1.15
    return int(math.ceil((by_chars + by_words) / 2.0))


def _load_encoder() -> Any:
    """Return a cached tiktoken encoder, or raise TokenizerError."""
    global _encoder, _encoder_failed
    if _encoder is not None:
        return _encoder
    try:
        import tiktoken  # type: ignore
    except ImportError:
        _encoder_failed = True
        raise TokenizerError("tiktoken is not installed (pip install 'promptlint[tiktoken]')") from None
    try:
        _encoder = tiktoken.get_encoding(ENCODING)
    except Exception as exc:  # offline machines cannot download the BPE data
        _encoder_failed = True
        raise TokenizerError("tiktoken encoding %r is unavailable: %s" % (ENCODING, exc)) from None
    return _encoder


def resolve_tokenizer(mode: Optional[str]) -> str:
    """Map a request (auto|tiktoken|heuristic) to the effective tokenizer name."""
    mode = (mode or "heuristic").strip().lower()
    if mode not in CHOICES:
        raise TokenizerError("unknown tokenizer %r (choose from %s)" % (mode, ", ".join(CHOICES)))
    if mode == "heuristic":
        return "heuristic"
    try:
        _load_encoder()
    except TokenizerError:
        if mode == "tiktoken":
            raise
        return "heuristic"
    return "tiktoken"


def use(name: str) -> None:
    """Select the tokenizer for this process (``tiktoken`` falls back to the heuristic if absent)."""
    global _current
    _current = "tiktoken" if name == "tiktoken" else "heuristic"


def current() -> str:
    return _current


def estimate_tokens(text: str) -> int:
    if _current == "tiktoken" and text:
        try:
            return len(_load_encoder().encode(text, disallowed_special=()))
        except TokenizerError:
            return heuristic_tokens(text)
    return heuristic_tokens(text)
