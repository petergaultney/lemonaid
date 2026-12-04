import pytest

from lemonaid.brief import lemon
from lemonaid.harness import own_session
from lemonaid.inbox import db

_BOTH = {"CLAUDE_CODE_SESSION_ID": "531543a1-c", "CODEX_THREAD_ID": "thread-1"}


def _unasked():
    raise AssertionError("the ancestry was read")


@pytest.mark.parametrize(
    ("env", "found"),
    [
        ({"CLAUDE_CODE_SESSION_ID": "c1"}, ("claude", "c1")),
        ({"CODEX_THREAD_ID": "t1"}, ("codex", "t1")),
        ({}, ("", "")),
    ],
)
def test_one_harness_s_variable_names_its_session_without_reading_the_ancestry(env, found):
    assert own_session.own(env, _unasked) == found


@pytest.mark.parametrize(
    ("ancestors", "found"),
    [
        (["/bin/zsh", "/opt/codex/bin/codex", "/bin/fish", "claude"], ("codex", "thread-1")),
        (["/bin/zsh", "/opt/codex/bin/codex-code-mode-host"], ("codex", "thread-1")),
        (["/bin/bash", "claude", "/opt/codex/bin/codex"], ("claude", "531543a1-c")),
        (["/bin/bash", "/versions/2.1.332", "codex"], ("claude", "531543a1-c")),
        (["/bin/zsh", "launchd"], ("codex", "thread-1")),
    ],
)
def test_with_both_set_the_nearest_harness_ancestor_decides(ancestors, found):
    assert own_session.own(_BOTH, lambda: ancestors) == found


def test_a_codex_lemon_on_a_daemon_started_from_claude_is_itself(monkeypatch):
    for name, value in _BOTH.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(own_session, "_ancestor_executables", lambda: ["/bin/zsh", "codex"])

    with db.connect() as conn:
        assert lemon.self_channel(conn) == "codex:thread-1"
