"""A comment on a lemon's brief, written into the brief by a document plugin
(stand/brief_comments.py)."""

import dataclasses

import pytest

from lemonaid.brief import attached
from lemonaid.doc_plugins import document, protocol
from lemonaid.inbox import db
from lemonaid.plugins import processes
from lemonaid.stand import brief_asks, brief_comments, brief_passages, vault_notes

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


def _add(path, owner="Ada", roots=(), plugins=(FAKE,), **changed):
    sent = {
        "brief": str(path),
        "where": _WHERE,
        "body": "Is that so?",
        "confirmed": "Ada",
        **changed,
    }
    return brief_comments.add(CHANNEL, sent, plugins, owner, "2026-12-18T20:00:00Z", roots)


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

    assert brief_comments.read(CHANNEL, (FAKE,), "", ()) == {"problem": brief_comments.NOT_OWNER}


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
    [thread] = brief_comments.read(CHANNEL, (FAKE,), "Ada", ())["threads"]

    assert _add(brief, thread=thread["id"], where=None) == {}
    assert brief.read_text().count("%% Ada: Is that so?") == 1


def test_a_reply_goes_in_after_an_unrelated_edit_but_not_to_a_changed_thread(brief):
    brief.write_text(_BRIEF + "%% Bo: why?\n")
    [thread] = brief_comments.read(CHANNEL, (FAKE,), "Ada", ())["threads"]

    brief.write_text(brief.read_text().replace("# Worker\n", "# Worker\n\nnew line\n"))
    assert _add(brief, thread=thread["id"], where=None) == {}

    brief.write_text(_BRIEF + "%% Bo: why not?\n")
    assert _add(brief, thread=thread["id"], where=None)["problem"]
    assert brief.read_text() == _BRIEF + "%% Bo: why not?\n"


def test_the_page_reads_the_briefs_threads_with_the_name_it_signs(brief):
    brief.write_text(_BRIEF + "%% Bo: why?\n")

    shown = brief_comments.read(CHANNEL, (FAKE,), "Ada", ())

    assert (shown["author"], shown["comments"], shown["brief"]) == ("Ada", True, str(brief))
    assert shown["digest"] == vault_notes.digest(brief.read_text())
    assert "why?" in shown["threads"][0]["comments"][0]["body"]


def test_a_lemon_without_a_brief_has_nothing_to_comment_on(brief):
    with db.connect() as conn:
        attached.detach(conn, CHANNEL)

    assert brief_comments.read(CHANNEL, (FAKE,), "Ada", ()) == {"problem": brief_comments.NO_BRIEF}
    assert _add(brief) == {"problem": brief_comments.NO_BRIEF}


_LINK = "obsidian://open?vault=trove&file=Plans%2Flaunch%23Which%20one"
_ASKING = f"# Worker\n\n## Now\n\n### Needs Ada\n\n- [Which one]({_LINK}): pick.\n"
_NOTE = (
    "# Launch\n\nKeep the runner API. Not here.\n\n## Which one\n\nI would try the first.\n\n"
    "- [ ] **Try the core.** Pass a directory.\n"
    "- [ ] **Keep the runner API.** Fix it.\n\n## Risks\n\nnone\n"
)
_SOURCE = "trove/Plans/launch.md#Which one"
_OPTION = {"block": "Keep the runner API. Fix it.", "start": 9, "end": 19}


@pytest.fixture
def note(brief, vault):
    brief.write_text(_ASKING)
    path = vault / "Plans" / "launch.md"
    path.write_text(_NOTE)
    return path


def test_a_comment_on_a_linked_question_goes_into_the_note_it_is_in(brief, vault, note):
    assert _add(brief, roots=(vault,), where=_OPTION, source=_SOURCE) == {"watched": False}
    assert note.read_text() == _NOTE.replace("Fix it.\n", "Fix it.\n%% Ada: Is that so?\n")
    assert brief.read_text() == _ASKING


def test_a_thread_in_a_linked_question_shows_in_the_brief_and_takes_a_reply(
    brief, vault, note, monkeypatch
):
    note.write_text(_NOTE + "%% Bo: why?\n")
    at = _NOTE.index("runner API.**")
    inside, outside = (
        protocol.Thread("a", "Bo", False, "?", "?", (at, at + 10)),
        protocol.Thread("b", "Bo", False, "?", "?", (_NOTE.index("none"), _NOTE.index("none") + 4)),
    )
    monkeypatch.setattr(
        document,
        "threads",
        lambda plugins, path, *_: [
            document.PluginReading(
                "fake",
                protocol.Reading((inside, outside) if path.name == note.name else (), (), True),
            )
        ],
    )

    [thread] = brief_comments.read(CHANNEL, (FAKE,), "Ada", (vault,))["threads"]

    assert thread["where"] == _OPTION
    assert thread["id"].startswith(_SOURCE)


def _threads_on(monkeypatch, path, text: str, words: str) -> None:
    """Has the fake plugin say its threads in the file at *path* are on *words*."""
    read = document.threads
    at = text.index(words)

    def spanned(plugins, of, *rest):
        for r in read(plugins, of, *rest):
            if of.name != path.name:
                yield r
                continue

            on = [dataclasses.replace(t, span=(at, at + len(words))) for t in r.reading.threads]
            yield dataclasses.replace(r, reading=dataclasses.replace(r.reading, threads=tuple(on)))

    monkeypatch.setattr(document, "threads", lambda *a: list(spanned(*a)))


def test_a_reply_in_a_linked_question_goes_into_its_note(brief, vault, note, monkeypatch):
    note.write_text(_NOTE + "%% Bo: why?\n")
    _threads_on(monkeypatch, note, _NOTE, "Pass a directory")
    [thread] = brief_comments.read(CHANNEL, (FAKE,), "Ada", (vault,))["threads"]

    assert _add(brief, roots=(vault,), thread=thread["id"], where=None) == {"watched": False}
    assert "%% Ada: Is that so?" in note.read_text()
    assert brief.read_text() == _ASKING


def test_a_reply_begun_in_a_section_the_brief_no_longer_shows_is_refused(
    brief, vault, note, monkeypatch
):
    note.write_text(_NOTE + "%% Bo: why?\n")
    _threads_on(monkeypatch, note, _NOTE, "Pass a directory")
    [thread] = brief_comments.read(CHANNEL, (FAKE,), "Ada", (vault,))["threads"]
    brief.write_text(_ASKING.replace("Which%20one", "Risks"))
    was = note.read_text()

    assert _add(brief, roots=(vault,), thread=thread["id"], where=None)["problem"]
    assert note.read_text() == was


def test_a_comment_begun_on_a_note_the_brief_no_longer_shows_goes_nowhere(brief, vault, note):
    other = vault / "Plans" / "other.md"
    other.write_text(_NOTE)
    brief.write_text(_ASKING.replace("launch", "other"))

    problem = _add(brief, roots=(vault,), where=_OPTION, source=_SOURCE)["problem"]

    assert problem == brief_passages.MISSING
    assert (note.read_text(), other.read_text()) == (_NOTE, _NOTE)


def test_words_moved_between_the_brief_and_a_note_take_no_comment(brief, vault, note):
    assert _add(brief, roots=(vault,), where=_OPTION)["problem"] == brief_passages.MISSING

    moved = "# Worker\n\nKeep the runner API. Fix it.\n"
    brief.write_text(moved)
    problem = _add(brief, roots=(vault,), where=_OPTION, source=_SOURCE)["problem"]

    assert problem == brief_passages.MISSING
    assert (brief.read_text(), note.read_text()) == (moved, _NOTE)


def test_each_drawing_says_which_blocks_are_from_a_note(brief, vault, note):
    assert brief_asks.drawn(_ASKING, (vault,), (FAKE,)) == [
        {
            "id": _SOURCE,
            "blocks": [
                "I would try the first.",
                "Try the core. Pass a directory.",
                "Keep the runner API. Fix it.",
            ],
        }
    ]


def test_a_note_is_read_once_for_all_its_sections(brief, vault, note, monkeypatch):
    brief.write_text(_ASKING + f"- [Risks]({_LINK.replace('Which%20one', 'Risks')})\n")
    read, reads = vault_notes.read, []
    monkeypatch.setattr(vault_notes, "read", lambda *a: reads.append(a) or read(*a))

    for polls in (1, 2):
        brief_comments.read(CHANNEL, (FAKE,), "Ada", (vault,))
        assert len(reads) == polls


@pytest.mark.parametrize("block", ["Keep the runner API. Not here.", "none"])
def test_a_part_of_the_note_the_brief_doesnt_draw_is_refused(brief, vault, note, block):
    where = {"block": block, "start": 0, "end": 4}

    assert _add(brief, roots=(vault,), where=where)["problem"] == brief_passages.MISSING
    assert note.read_text() == _NOTE


def test_a_line_both_the_brief_and_a_linked_question_have_is_refused(brief, vault, note):
    brief.write_text(_ASKING + "\n## Goal\n\nKeep the runner API. Fix it.\n")

    assert (
        _add(brief, roots=(vault,), where=_OPTION, source=_SOURCE)["problem"]
        == brief_passages.REPEATED
    )
    assert note.read_text() == _NOTE


def test_a_note_outside_the_vaults_takes_no_comment(brief, vault, note, tmp_path):
    assert _add(brief, roots=(tmp_path / "other",), where=_OPTION, source=_SOURCE)["problem"]
    assert note.read_text() == _NOTE


def test_a_brief_s_thread_is_resolved_and_then_reads_so(brief):
    brief.write_text(_BRIEF + "%% Bo: why?\n")
    plugins = (fake("--resolves"),)
    [thread] = brief_comments.read(CHANNEL, plugins, "Ada", ())["threads"]
    assert (thread["resolved"], thread["resolvable"]) == (False, True)

    resolving = {"thread": thread["id"], "where": None, "body": None, "resolve": True}
    assert _add(brief, plugins=plugins, **resolving) == {}

    assert brief.read_text() == _BRIEF + "%% Bo: why? (resolved)\n"
    [thread] = brief_comments.read(CHANNEL, plugins, "Ada", ())["threads"]
    assert (thread["resolved"], thread["resolvable"]) == (True, False)


def test_a_thread_on_a_linked_question_is_resolved_in_its_note(brief, vault, note, monkeypatch):
    note.write_text(_NOTE + "%% Bo: why?\n")
    _threads_on(monkeypatch, note, _NOTE, "Pass a directory")
    plugins = (fake("--resolves"),)
    [thread] = brief_comments.read(CHANNEL, plugins, "Ada", (vault,))["threads"]

    resolving = {"thread": thread["id"], "where": None, "body": None, "resolve": True}
    assert "problem" not in _add(brief, roots=(vault,), plugins=plugins, **resolving)

    assert note.read_text() == _NOTE + "%% Bo: why? (resolved)\n"
    assert brief.read_text() == _ASKING
