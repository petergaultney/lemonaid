"""A comment on a lemon's brief, written into the brief by a document plugin
(stand/brief_comments.py)."""

import pytest

from lemonaid.brief import attached
from lemonaid.inbox import db
from lemonaid.plugins import processes
from lemonaid.stand import brief_comments, vault_notes

from ..doc_plugins.shared import fake
from .shared import CHANNEL

FAKE = fake()
_BRIEF = "---\ntype: Brief\n---\n# Worker\n\n## Now\n\nship the parser\n"
_WHERE = {"block": "ship the parser", "start": 5, "end": 15}


@pytest.fixture(autouse=True)
def _fresh_plugins():
    yield
    processes.close()
    processes._failed_at.clear()


def _add(path, owner="Ada", **changed):
    sent = {
        "brief": str(path),
        "where": _WHERE,
        "body": "Is that so?",
        "confirmed": "Ada",
        **changed,
    }
    return brief_comments.add(CHANNEL, sent, (FAKE,), owner, "2026-12-18T20:00:00Z")


def test_a_comment_goes_into_the_brief_after_the_passage(brief):
    brief.write_text(_BRIEF)

    assert _add(brief) == {}
    assert brief.read_text() == _BRIEF + "%% Ada: Is that so?\n"


def test_a_passage_the_page_cant_place_is_refused_and_nothing_is_written(brief):
    brief.write_text(_BRIEF + "\nship the parser\n")

    assert "more than once" in _add(brief)["problem"]
    assert "%%" not in brief.read_text()


@pytest.mark.parametrize(("owner", "confirmed"), [("", ""), ("", "Ada"), ("Ada", "Bo")])
def test_without_the_owner_confirmed_nothing_is_written(brief, owner, confirmed):
    brief.write_text(_BRIEF)

    assert _add(brief, owner, confirmed=confirmed)["problem"] == brief_comments.NOT_OWNER
    assert brief.read_text() == _BRIEF


def test_without_the_owner_nothing_is_read(brief):
    brief.write_text(_BRIEF + "%% Bo: why?\n")

    assert brief_comments.read(CHANNEL, (FAKE,), "") == {"problem": brief_comments.NOT_OWNER}


def test_a_comment_goes_in_after_another_part_of_the_brief_changed(brief):
    changed = _BRIEF.replace("# Worker\n", "# Worker\n\nthe parser is next\n")
    brief.write_text(changed)

    assert _add(brief) == {}
    assert brief.read_text() == changed + "%% Ada: Is that so?\n"


def test_a_comment_on_a_line_that_changed_is_refused(brief):
    changed = _BRIEF.replace("ship the parser", "ship the lexer")
    brief.write_text(changed)

    assert "isn't in the brief" in _add(brief)["problem"]
    assert brief.read_text() == changed


def test_a_comment_for_a_brief_the_lemon_no_longer_has_is_refused(brief, tmp_path):
    brief.write_text(_BRIEF)

    assert "another brief" in _add(brief, brief=str(tmp_path / "old.md"))["problem"]
    assert brief.read_text() == _BRIEF


def test_a_reply_goes_into_the_thread_the_page_names(brief):
    brief.write_text(_BRIEF + "%% Bo: why?\n")
    [thread] = brief_comments.read(CHANNEL, (FAKE,), "Ada")["threads"]

    assert _add(brief, thread=thread["id"], where=None) == {}
    assert brief.read_text().count("%% Ada: Is that so?") == 1


def test_a_reply_goes_in_after_an_unrelated_edit_but_not_to_a_changed_thread(brief):
    brief.write_text(_BRIEF + "%% Bo: why?\n")
    [thread] = brief_comments.read(CHANNEL, (FAKE,), "Ada")["threads"]

    brief.write_text(brief.read_text().replace("# Worker\n", "# Worker\n\nnew line\n"))
    assert _add(brief, thread=thread["id"], where=None) == {}

    brief.write_text(_BRIEF + "%% Bo: why not?\n")
    assert _add(brief, thread=thread["id"], where=None)["problem"]
    assert brief.read_text() == _BRIEF + "%% Bo: why not?\n"


def test_the_page_reads_the_briefs_threads_with_the_name_it_signs(brief):
    brief.write_text(_BRIEF + "%% Bo: why?\n")

    shown = brief_comments.read(CHANNEL, (FAKE,), "Ada")

    assert (shown["author"], shown["comments"], shown["brief"]) == ("Ada", True, str(brief))
    assert shown["digest"] == vault_notes.digest(brief.read_text())
    assert "why?" in shown["threads"][0]["comments"][0]["body"]


def test_a_lemon_without_a_brief_has_nothing_to_comment_on(brief):
    with db.connect() as conn:
        attached.detach(conn, CHANNEL)

    assert brief_comments.read(CHANNEL, (FAKE,), "Ada") == {"problem": brief_comments.NO_BRIEF}
    assert _add(brief) == {"problem": brief_comments.NO_BRIEF}
