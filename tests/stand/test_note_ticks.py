"""A task item ticked in a vault note (stand/note_ticks.py)."""

import os

from lemonaid.stand import note_ticks, vault_notes

from .shared import CHANNEL

_LINK = "[plan](obsidian://open?vault=trove&file=Plans%2Flaunch)\n"
_NOTE = "# Launch\n\n- [ ] Yes\n- [x] No\n  - [ ] Maybe\n\n```\n- [ ] in code\n```\n"


def _write(vault, text=_NOTE):
    (vault / "Plans" / "launch.md").write_text(text)


def _sent(vault, **changed) -> dict:
    text = (vault / "Plans" / "launch.md").read_bytes().decode()
    return {
        "vault": "trove",
        "file": "Plans/launch",
        "digest": vault_notes.digest(text),
        "n": 0,
        "of": 3,
        "line": "- [ ] Yes",
        "checked": True,
        "confirmed": "Ada",
        **changed,
    }


def _tick(vault, sent, owner="Ada"):
    return note_ticks.tick(CHANNEL, sent, (vault,), owner)


def _text(vault) -> str:
    return (vault / "Plans" / "launch.md").read_bytes().decode()


def test_a_box_is_ticked_in_the_file_and_nothing_else_changes(vault, brief):
    brief.write_text(_LINK)
    _write(vault, _NOTE.replace("\n```\n- [ ] in code\n```\n", ""))

    assert _tick(vault, _sent(vault, of=3)) == {}
    assert _text(vault) == "# Launch\n\n- [x] Yes\n- [x] No\n  - [ ] Maybe\n"
    assert sorted(os.listdir(vault / "Plans")) == ["launch.md", "other.md"]


def test_a_ticked_box_is_unticked_and_a_nested_one_found_by_its_index(vault, brief):
    brief.write_text(_LINK)
    _write(vault, "- [ ] Yes\n- [x] No\n  - [ ] Maybe\n")

    assert _tick(vault, _sent(vault, n=1, line="- [x] No", checked=False)) == {}
    assert _text(vault) == "- [ ] Yes\n- [ ] No\n  - [ ] Maybe\n"


def test_an_indented_item_is_ticked_by_its_index(vault, brief):
    brief.write_text(_LINK)
    _write(vault, "- [ ] Yes\n- [x] No\n  - [ ] Maybe\n")

    assert _tick(vault, _sent(vault, n=2, line="  - [ ] Maybe")) == {}
    assert _text(vault) == "- [ ] Yes\n- [x] No\n  - [x] Maybe\n"


def test_a_box_in_a_note_with_crlf_keeps_its_line_endings(vault, brief):
    brief.write_text(_LINK)
    _write(vault, "- [ ] Yes\r\n- [ ] No\r\n")

    assert _tick(vault, _sent(vault, n=1, of=2, line="- [ ] No\r")) == {}
    assert _text(vault) == "- [ ] Yes\r\n- [x] No\r\n"


def test_a_note_that_changed_since_the_page_read_it_is_left_alone(vault, brief):
    brief.write_text(_LINK)
    _write(vault, "- [ ] Yes\n")
    sent = _sent(vault, of=1)
    _write(vault, "- [ ] Yes\nmore\n")

    assert "changed" in _tick(vault, sent)["problem"]
    assert _text(vault) == "- [ ] Yes\nmore\n"


def test_a_page_that_counted_a_task_line_in_a_code_fence_differently_changes_nothing(vault, brief):
    brief.write_text(_LINK)
    _write(vault)

    assert "which box" in _tick(vault, _sent(vault, of=3))["problem"]
    assert _text(vault) == _NOTE


def test_a_line_other_than_the_one_the_page_showed_is_refused(vault, brief):
    brief.write_text(_LINK)
    _write(vault, "- [ ] Yes\n- [ ] No\n")

    assert (
        "isn't what the page showed" in _tick(vault, _sent(vault, of=2, line="- [ ] No"))["problem"]
    )
    assert _text(vault) == "- [ ] Yes\n- [ ] No\n"


def test_only_the_owner_ticks(vault, brief):
    brief.write_text(_LINK)
    _write(vault, "- [ ] Yes\n")

    assert "owner" in _tick(vault, _sent(vault, of=1), owner="")["problem"]
    assert "owner" in _tick(vault, _sent(vault, of=1, confirmed="Bo"))["problem"]
    assert _text(vault) == "- [ ] Yes\n"


def test_a_note_the_brief_doesnt_link_to_is_refused(vault, brief):
    _write(vault, "- [ ] Yes\n")

    assert _tick(vault, _sent(vault, of=1)) == {"problem": vault_notes.NOT_LINKED}
    assert _text(vault) == "- [ ] Yes\n"
