from __future__ import annotations

import pytest

from promptlint import Config, lint_text


def run(text, rule=None, config=None):
    diags = lint_text(text, "t.txt", config)
    return [d for d in diags if rule is None or d.rule_id == rule]


@pytest.fixture
def lint():
    return run
