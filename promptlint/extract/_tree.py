"""Tiny document tree shared by the JSON and YAML front ends, plus the prompt-key walker."""
from __future__ import annotations

from typing import Callable, List, Optional, Set, Tuple

from ._base import SKIP_ROLES, Segment, is_prompt_name, keep, snake


class Scalar:
    def __init__(self, make: Callable[[], Segment], is_str: bool = True) -> None:
        self._make = make
        self.is_str = is_str
        self._seg: Optional[Segment] = None

    def segment(self) -> Segment:
        if self._seg is None:
            self._seg = self._make()
        return self._seg


class MapNode:
    def __init__(self, items: List[Tuple[str, object]]) -> None:
        self.items = items

    def get(self, key: str):
        for k, v in self.items:
            if k == key:
                return v
        return None


class SeqNode:
    def __init__(self, items: List[object]) -> None:
        self.items = items


_CONTEXT_KEYS = {"messages", "conversation", "history", "chat", "prompts"}


def _text_of(node) -> str:
    return node.segment().text if isinstance(node, Scalar) and node.is_str else ""


def collect(roots: List[object]) -> List[Segment]:
    """Walk parsed documents and return prompt segments (system/instructions/prompt/template keys,
    chat ``content`` with a role, OpenAI style content parts)."""
    out: List[Segment] = []
    seen: Set[int] = set()

    def emit(node) -> None:
        if isinstance(node, Scalar) and node.is_str and id(node) not in seen:
            seen.add(id(node))
            seg = node.segment()
            if keep(seg):
                out.append(seg)

    def strings(value) -> None:
        if isinstance(value, Scalar):
            emit(value)
        elif isinstance(value, SeqNode):
            for item in value.items:
                if isinstance(item, Scalar):
                    emit(item)
                elif isinstance(item, MapNode):  # OpenAI content parts {"type": "text", "text": ...}
                    t = item.get("text")
                    if t is not None:
                        emit(t)

    def walk(node, in_ctx: bool, visited: Set[int]) -> None:
        if id(node) in visited:
            return
        if isinstance(node, MapNode):
            visited.add(id(node))
            role = _text_of(node.get("role")).strip().lower()
            has_role = node.get("role") is not None
            for key, value in node.items:
                matched = is_prompt_name(key, templates=True) or (
                    snake(key) == "content" and (has_role or in_ctx))
                if matched and role not in SKIP_ROLES:
                    strings(value)
                walk(value, snake(key) in _CONTEXT_KEYS, visited)
        elif isinstance(node, SeqNode):
            visited.add(id(node))
            for item in node.items:
                walk(item, in_ctx, visited)

    for root in roots:
        walk(root, False, set())
    out.sort(key=lambda s: s.pos_map[0])
    return out
