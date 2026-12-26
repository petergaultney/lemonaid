"""A comment on a vault note, written by a document plugin (stand/vault_comments.py)."""

import hashlib
import os

import pytest

from lemonaid.doc_plugins import write
from lemonaid.plugins import processes
from lemonaid.stand import note_rebase, vault_comments, vault_notes

from ..doc_plugins.shared import RELAY, fake
from .shared import CHANNEL

FAKE = fake()
_LINK = "[plan](obsidian://open?vault=trove&file=Plans%2Flaunch)\n"


@pytest.fixture(autouse=True)
def _fresh_plugins():
    yield
    processes.close()
    processes._failed_at.clear()


def _shown(text: str) -> str:
    """*text* as the page shows it, with the fake plugin's comments taken out."""
    return "".join(line for line in text.splitlines(keepends=True) if not line.startswith("%% "))


def _sent(vault, **changed) -> dict:
    return {
        "vault": "trove",
        "file": "Plans/launch",
        "read": _shown((vault / "Plans" / "launch.md").read_text()),
        "start": 20,
        "end": 24,
        "body": "Is that so?",
        "confirmed": "Ada",
        **changed,
    }


def _add(vault, sent, owner="Ada", plugins=(FAKE,)):
    return vault_comments.add(CHANNEL, sent, (vault,), plugins, owner, "2026-12-17T20:00:00Z")


def test_a_comment_goes_into_the_note_after_the_passage(vault, brief):
    brief.write_text(_LINK)

    assert _add(vault, _sent(vault)) == {"watched": False}
    assert (vault / "Plans" / "launch.md").read_text() == (
        "# Launch\n\n## Risks\n\nnone\n%% Ada: Is that so?\n"
    )
    assert sorted(os.listdir(vault / "Plans")) == ["launch.md", "other.md"]


def test_the_answer_says_when_the_brief_watches_the_note(vault, brief):
    note = vault / "Plans" / "launch.md"
    brief.write_text(f"{_LINK}\n## Watching\n\n- `lemonaid watch doc --wait '{note}'`\n")

    assert _add(vault, _sent(vault)) == {"watched": True}


@pytest.mark.parametrize(("owner", "confirmed"), [("", ""), ("", "Ada"), ("Ada", "Bo")])
def test_without_the_owner_confirmed_nothing_is_written(vault, brief, owner, confirmed):
    brief.write_text(_LINK)
    before = (vault / "Plans" / "launch.md").read_text()

    assert "problem" in _add(vault, _sent(vault, confirmed=confirmed), owner)
    assert (vault / "Plans" / "launch.md").read_text() == before


def test_a_note_saved_since_it_was_read_is_left_alone_even_at_the_same_time(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    sent = _sent(vault)
    was = os.stat(note)
    note.write_text(note.read_text().replace("none", "some"))
    os.utime(note, ns=(was.st_atime_ns, was.st_mtime_ns))

    assert _add(vault, sent) == {"problem": note_rebase.CHANGED}
    assert "some" in note.read_text()


def test_a_comment_follows_its_passage_in_a_note_edited_since_it_was_read(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    sent = _sent(vault)
    note.write_text("# Launch\n\nnone yet\n\n## Risks\n\nalmost none left\n%% Bo: hm\n")

    was = note.read_text()
    moved = _add(vault, sent)["moved"]
    assert moved["read"][moved["start"] : moved["end"]] == "none"
    assert note.read_text() == was  # the page looks at the place first
    assert _add(vault, sent | moved) == {"watched": False}
    assert "almost none left\n%% Ada: Is that so?\n" in note.read_text()


def test_a_passage_edited_away_since_it_was_read_is_refused(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    sent = _sent(vault)
    note.write_text(note.read_text().replace("none", "some"))
    was = note.read_text()

    assert _add(vault, sent) == {"problem": note_rebase.CHANGED}
    assert note.read_text() == was


def test_a_reply_goes_in_though_another_thread_changed(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    note.write_text(note.read_text() + "%% Bo: Why?\n")
    sent = _sent(vault, thread=_bos_thread("fake"), start=None, end=None, body="Because.")
    note.write_text(note.read_text() + "%% Cy: Something else\n")

    assert _add(vault, sent) == {"watched": False}
    assert note.read_text().endswith("%% Ada: Because.\n")


def test_a_note_saved_while_the_plugin_formats_is_left_alone(vault, brief, monkeypatch):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"

    def saved_meanwhile(plugin, path, text, *rest):
        note.write_text("someone else's save\n")
        return text + "%% Ada: Is that so?\n"

    monkeypatch.setattr(write, "comment", saved_meanwhile)

    assert "changed while the comment was being added" in _add(vault, _sent(vault))["problem"]
    assert note.read_text() == "someone else's save\n"


def test_a_folder_moved_out_of_the_vault_while_the_plugin_formats_gets_nothing(
    vault, brief, tmp_path, monkeypatch
):
    brief.write_text(_LINK)
    elsewhere = tmp_path / "elsewhere"

    def moved_meanwhile(plugin, path, text, *rest):
        os.rename(vault / "Plans", elsewhere)
        (vault / "Plans").mkdir()
        return text + "%% Ada: Is that so?\n"

    monkeypatch.setattr(write, "comment", moved_meanwhile)

    assert "problem" in _add(vault, _sent(vault))
    assert "%%" not in (elsewhere / "launch.md").read_text()
    assert sorted(os.listdir(elsewhere)) == ["launch.md", "other.md"]
    assert os.listdir(vault / "Plans") == []


def test_a_note_the_brief_no_longer_links_is_refused(vault, brief):
    brief.write_text("# Worker\n")

    assert _add(vault, _sent(vault)) == {"problem": vault_notes.NOT_LINKED}


def test_the_first_plugin_with_a_comment_operation_writes_it(vault, brief):
    brief.write_text(_LINK)

    assert _add(vault, _sent(vault), plugins=(fake("--no-comment", name="first"), FAKE)) == {
        "watched": False
    }
    assert "%% Ada: Is that so?" in (vault / "Plans" / "launch.md").read_text()


def test_relay_ahead_of_a_writer_passes_each_comment_on(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"

    assert _add(vault, _sent(vault), plugins=(RELAY, FAKE)) == {"watched": False}
    assert _add(vault, _sent(vault, body="And now?"), plugins=(RELAY, FAKE)) == {"watched": False}
    assert note.read_text().count("%% Ada:") == 2


def test_without_a_plugin_that_writes_comments_the_note_is_left_alone(vault, brief):
    brief.write_text(_LINK)
    before = (vault / "Plans" / "launch.md").read_text()

    for plugins in ((), (fake("--no-comment"),)):
        assert _add(vault, _sent(vault), plugins=plugins) == {
            "problem": "the note wasn't changed: no document plugin here writes comments"
        }
    assert (vault / "Plans" / "launch.md").read_text() == before


def test_a_plugin_that_fails_leaves_the_note_and_says_why(vault, brief):
    brief.write_text(_LINK)
    before = (vault / "Plans" / "launch.md").read_text()

    found = _add(vault, _sent(vault), plugins=(fake("--crash"), FAKE))

    assert found["problem"].startswith("it may or may not be in the note (fake exited")
    assert (vault / "Plans" / "launch.md").read_text() == before


def test_a_linked_note_that_is_a_symlink_is_not_written(vault, brief, tmp_path):
    (tmp_path / "secret.md").write_text("none\n")
    os.symlink(tmp_path / "secret.md", vault / "Plans" / "linked.md")
    brief.write_text("[x](obsidian://open?vault=trove&file=Plans%2Flinked)\n")

    found = _add(vault, _sent(vault, file="Plans/linked"))

    assert "problem" in found
    assert (tmp_path / "secret.md").read_text() == "none\n"


def test_a_comment_below_another_goes_where_the_page_showed_the_passage(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    note.write_text("first\n%% Bo: reply\nlater\n")

    found = _add(vault, _sent(vault, start=6, end=11))

    assert found == {"watched": False}
    assert note.read_text() == "first\n%% Bo: reply\nlater\n%% Ada: Is that so?\n"


def test_a_passage_also_in_a_comment_is_the_copy_the_page_showed(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    note.write_text("first\n%% Bo: later\nlater\n")

    assert _add(vault, _sent(vault, start=6, end=11)) == {"watched": False}
    assert note.read_text() == "first\n%% Bo: later\nlater\n%% Ada: Is that so?\n"


def _bos_thread(plugin: str) -> str:
    return f"{plugin}:fake-{hashlib.sha1(b'Bo: Why?').hexdigest()[:12]}"


@pytest.mark.parametrize("plugin", ["fake", "other"])
def test_a_reply_goes_to_a_thread_a_plugin_reports_in_the_note(vault, brief, plugin):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    note.write_text(note.read_text() + "%% Bo: Why?\n")
    sent = _sent(vault, thread=_bos_thread(plugin), start=None, end=None, body="Because.")

    assert _add(vault, sent, plugins=(FAKE, fake(name="other"))) == {"watched": False}
    assert note.read_text().endswith("%% Bo: Why?\n%% Ada: Because.\n")


@pytest.mark.parametrize("flags", [("--resolves",), ("--resolves", "--writes")])
def test_a_thread_is_resolved_without_a_comment(vault, brief, flags):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    was = note.read_text() + "%% Bo: Why?\n"
    note.write_text(was)
    sent = _sent(vault, thread=_bos_thread("fake"), resolve=True, body=None)

    assert "problem" not in _add(vault, sent, plugins=(fake(*flags),))
    assert note.read_text() == was.replace("Why?", "Why? (resolved)")


def test_a_thread_its_plugin_doesnt_offer_to_resolve_is_left_open(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    was = note.read_text() + "%% Bo: Why?\n"
    note.write_text(was)
    sent = _sent(vault, thread=_bos_thread("fake"), resolve=True, body=None)

    assert "can't be resolved here" in _add(vault, sent)["problem"]
    assert note.read_text() == was


def test_a_thread_with_more_in_it_than_was_read_is_not_resolved(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    was = note.read_text() + "%% Bo: Why? And when?\n"
    note.write_text(was)
    sent = _sent(vault, thread=_bos_thread("fake"), resolve=True, body=None)

    assert "open it again" in _add(vault, sent, plugins=(fake("--resolves"),))["problem"]
    assert note.read_text() == was


@pytest.mark.parametrize("thread", ["fake:fake-0123", "marj:" + "a" * 12, "fake", 7])
def test_a_reply_to_a_thread_the_note_doesnt_have_now_is_refused(vault, brief, thread):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    note.write_text(note.read_text() + "%% Bo: Why?\n")
    was = note.read_text()

    answer = _add(vault, _sent(vault, thread=thread, body="Because."))

    assert answer == {
        "problem": "can't change the note: that thread isn't in the file as it is now: open it again"
    }
    assert note.read_text() == was


def test_a_reply_in_a_thread_of_a_plugin_that_doesnt_write_says_so(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    note.write_text(note.read_text() + "%% Bo: Why?\n")
    was = note.read_text()

    answer = _add(
        vault,
        _sent(vault, thread=_bos_thread("fake"), body="Because."),
        plugins=(fake("--no-comment"),),
    )

    assert answer == {
        "problem": "the note wasn't changed: fake doesn't write comments: reply in Obsidian"
    }
    assert note.read_text() == was


def test_a_plugin_that_writes_comments_itself_writes_the_note(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    writer = fake("--writes", "--no-comment")

    assert _add(vault, _sent(vault), plugins=(writer,)) == {"watched": False}
    sent = _sent(vault, thread=_bos_thread("fake"), start=None, end=None, body="Because.")
    note.write_text(note.read_text() + "%% Bo: Why?\n")
    assert _add(vault, sent, plugins=(writer,)) == {"watched": False}

    assert note.read_text() == (
        "# Launch\n\n## Risks\n\nnone\n%% Ada: Is that so?\n%% Bo: Why?\n%% Ada: Because.\n"
    )
    assert sorted(os.listdir(vault / "Plans")) == ["launch.md", "other.md"]


def test_a_plugin_that_writes_refuses_a_note_saved_after_the_stand_checked_it(
    vault, brief, monkeypatch
):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    checked = vault_comments.unchanged

    def then_saved(*args):
        checked(*args)
        note.write_text(note.read_text() + "saved elsewhere\n")

    monkeypatch.setattr(vault_comments, "unchanged", then_saved)

    assert _add(vault, _sent(vault), plugins=(fake("--writes"),)) == {
        "problem": "the note wasn't changed: fake: the file changed"
    }
    assert "%% Ada" not in note.read_text()


def test_a_plugin_that_wrote_but_didnt_say_so_leaves_the_reader_to_check(vault, brief):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"

    answer = _add(vault, _sent(vault), plugins=(fake("--writes", "--write-then-exit"), FAKE))

    assert answer["problem"].startswith("it may or may not be in the note (fake exited")
    assert note.read_text().count("%% Ada: Is that so?") == 1


def test_a_plugin_that_writes_refuses_a_note_replaced_after_the_stand_checked_it(
    vault, brief, monkeypatch
):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    checked = vault_comments.unchanged

    def then_replaced(*args):
        checked(*args)
        (vault / "Plans" / "copy.md").write_text(note.read_text())
        (vault / "Plans" / "copy.md").replace(note)  # the same text, another file

    monkeypatch.setattr(vault_comments, "unchanged", then_replaced)

    assert _add(vault, _sent(vault), plugins=(fake("--writes"),)) == {
        "problem": "the note wasn't changed: fake: not the file you read"
    }
    assert "%% Ada" not in note.read_text()


def test_a_note_replaced_while_the_stand_first_reads_it_is_refused(vault, brief, monkeypatch):
    brief.write_text(_LINK)
    note = vault / "Plans" / "launch.md"
    opened = vault_notes.opened
    replaced = []

    def read_then_replaced(at, name):
        read = opened(at, name)
        if not replaced:
            replaced.append(True)
            (vault / "Plans" / "copy.md").write_text(note.read_text())
            (vault / "Plans" / "copy.md").replace(note)  # the same text, another file
        return read

    monkeypatch.setattr(vault_notes, "opened", read_then_replaced)

    assert _add(vault, _sent(vault), plugins=(fake("--writes"),)) == {
        "problem": "can't change the note: the note changed while the comment was being added"
    }
    assert "%% Ada" not in note.read_text()
