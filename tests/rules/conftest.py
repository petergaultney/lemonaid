import types

import pytest

from lemonaid.rules import claude_turns


@pytest.fixture(autouse=True)
def _not_a_print_session(monkeypatch):
    """The check leaves `claude -p` sessions alone, and the suite may run under one."""
    monkeypatch.setattr(
        claude_turns, "print_mode", types.SimpleNamespace(is_print_session=lambda: False)
    )
