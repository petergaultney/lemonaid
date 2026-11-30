"""`lemonaid watch doc` with pith configured before Relay, as the docs say to set it up."""

import sys

import pytest

from lemonaid.doc_plugins import plugin
from lemonaid.plugins import command, processes
from lemonaid.watch import doc_events
from pith.comments import edits

_ME = "HillyHad (Author)"
_PITH = command.Plugin("pith", (sys.executable, "-I", "-m", "pith", "doc-plugin"))


@pytest.fixture(autouse=True)
def _fresh_plugins():
    yield
    processes.close()
    processes._failed_at.clear()


def _poll(w) -> list[str]:
    sent: list[str] = []
    doc_events.poll(w, lambda message: sent.append(message) or True)
    return sent


def _comment(doc, author: str) -> None:
    text = doc.read_text()
    added = edits.add_comment(
        text, "markdown", 0, 6, author=author, body="is this right?", at="2026-11-30T10:00:00Z"
    )
    doc.write_text(edits.apply(text, added.edits))


def test_a_person_s_comment_wakes_the_lemon_once_and_is_no_body_edit(tmp_path) -> None:
    doc = tmp_path / "guide.md"
    doc.write_text("# Guide\n\nA claim.\n")
    w = doc_events.open_watch(
        tmp_path / "state", doc, _ME, [], edits=True, quiet=0,
        plugins=[_PITH, plugin.defaults()[0]],
    )  # fmt: skip
    assert _poll(w) == []

    _comment(doc, "Caleb Gregory")

    [message] = _poll(w) + _poll(w)
    assert "is this right?" in message and "pith comments reply" in message
    assert _poll(w) == []
