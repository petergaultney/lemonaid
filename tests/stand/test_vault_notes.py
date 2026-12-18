"""A vault note the stand serves only while its lemon's brief links to it (stand/vault_notes.py)."""

import os

import pytest

from lemonaid.brief import attached
from lemonaid.brief import store as brief_store
from lemonaid.inbox import db
from lemonaid.stand import vault_notes

CHANNEL = "claude:abc"


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "trove"
    (root / "Plans").mkdir(parents=True)
    (root / "Plans" / "launch.md").write_text("# Launch\n\n## Risks\n\nnone\n")
    (root / "Plans" / "other.md").write_text("other\n")
    return root


@pytest.fixture
def brief():
    path = brief_store.briefs_dir() / "worker.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Worker\n")
    with db.connect() as conn:
        db.register_working(conn, CHANNEL, "", name="worker", switch_source="tmux")
        attached.attach(conn, CHANNEL, path)
    return path


def _read(vault, file, roots):
    return vault_notes.read(CHANNEL, vault, file, roots, ())


def test_a_note_the_brief_links_is_read_with_where_and_when_it_was_written(vault, brief):
    brief.write_text(
        "## Docs\n\n- [plan](obsidian://open?vault=trove&file=Plans%2Flaunch%23Risks)\n"
    )

    found = _read("trove", "Plans/launch#Risks", [vault])

    assert found["text"].startswith("# Launch")
    assert found["file"] == "Plans/launch.md"
    assert found["changed"] == (vault / "Plans" / "launch.md").stat().st_mtime
    assert found["host"]


def test_a_path_under_a_vault_root_counts_as_a_link(vault, brief):
    brief.write_text(f"See {vault}/Plans/launch.md for it.\n")

    assert vault_notes.of_brief(CHANNEL, [vault]) == {vault_notes.Note("trove", "Plans/launch.md")}


def test_a_note_the_brief_doesnt_link_is_refused(vault, brief):
    brief.write_text("[plan](obsidian://open?vault=trove&file=Plans%2Flaunch)\n")

    assert _read("trove", "Plans/other", [vault]) == {"problem": vault_notes._NOT_LINKED}


def test_taking_the_link_out_of_the_brief_stops_the_note_being_served(vault, brief):
    brief.write_text("[plan](obsidian://open?vault=trove&file=Plans%2Flaunch)\n")
    assert "text" in _read("trove", "Plans/launch", [vault])

    brief.write_text("# Worker\n")

    assert _read("trove", "Plans/launch", [vault]) == {"problem": vault_notes._NOT_LINKED}


def test_a_vault_this_machine_isnt_configured_with_is_refused(vault, brief):
    brief.write_text("[plan](obsidian://open?vault=work&file=Plans%2Flaunch)\n")

    assert vault_notes.of_brief(CHANNEL, [vault]) == frozenset()
    assert _read("work", "Plans/launch", [vault]) == {"problem": vault_notes._NOT_LINKED}


@pytest.mark.parametrize(
    "file", ["../trove/Plans/launch", "Plans/../Plans/launch", "/etc/hosts", "./Plans/launch", ""]
)
def test_a_path_that_could_leave_the_vault_names_no_note(file):
    assert vault_notes.note("trove", file) is None


def test_a_link_that_would_leave_the_vault_grants_nothing(vault, brief):
    brief.write_text("[x](obsidian://open?vault=trove&file=..%2Fsecret)\n")

    assert vault_notes.of_brief(CHANNEL, [vault]) == frozenset()


def test_a_linked_note_that_is_a_symlink_is_refused(vault, brief, tmp_path):
    (tmp_path / "secret.md").write_text("secret\n")
    os.symlink(tmp_path / "secret.md", vault / "Plans" / "linked.md")
    brief.write_text("[x](obsidian://open?vault=trove&file=Plans%2Flinked)\n")

    found = _read("trove", "Plans/linked", [vault])

    assert "text" not in found
    assert found["problem"].startswith("can't read the note")


def test_a_linked_note_under_a_symlinked_folder_is_refused(vault, brief, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "secret.md").write_text("secret\n")
    os.symlink(tmp_path / "elsewhere", vault / "Hop")
    brief.write_text("[x](obsidian://open?vault=trove&file=Hop%2Fsecret)\n")

    assert "text" not in _read("trove", "Hop/secret", [vault])


def test_a_linked_folder_named_like_a_note_is_refused(vault, brief):
    (vault / "Odd.md").mkdir()
    brief.write_text("[x](obsidian://open?vault=trove&file=Odd)\n")

    assert "text" not in _read("trove", "Odd", [vault])


def test_a_linked_note_missing_from_this_machine_says_so(vault, brief):
    brief.write_text("[x](obsidian://open?vault=trove&file=Plans%2Fgone)\n")

    assert _read("trove", "Plans/gone", [vault]) == {"problem": "the note isn't on this machine"}


def test_a_lemon_without_a_brief_serves_nothing(vault):
    assert _read("trove", "Plans/launch", [vault]) == {"problem": vault_notes._NOT_LINKED}


def test_a_link_with_parentheses_grants_only_the_note_it_names(vault, brief):
    (vault / "Plan.md").write_text("plan\n")
    (vault / "Plan(2026).md").write_text("plan 2026\n")
    brief.write_text("[plan](obsidian://open?vault=trove&file=Plan(2026))\n")

    assert vault_notes.of_brief(CHANNEL, [vault]) == {vault_notes.Note("trove", "Plan(2026).md")}


def test_a_link_with_an_apostrophe_grants_the_whole_name(vault, brief):
    brief.write_text("[plan](obsidian://open?vault=trove&file=Ada's%20plan)\n")

    assert vault_notes.of_brief(CHANNEL, [vault]) == {vault_notes.Note("trove", "Ada's plan.md")}


@pytest.mark.parametrize(
    "written",
    [
        "`obsidian://open?vault=trove&file=Plans%2Flaunch`\n",
        "```\n[plan](obsidian://open?vault=trove&file=Plans%2Flaunch)\n```\n",
        "![plan](obsidian://open?vault=trove&file=Plans%2Flaunch)\n",
    ],
)
def test_a_link_in_code_or_an_image_grants_nothing(vault, brief, written):
    brief.write_text(written)

    assert vault_notes.of_brief(CHANNEL, [vault]) == set()


def test_a_link_nested_in_parentheses_grants_nothing_shorter(vault, brief):
    (vault / "Plan.md").write_text("plan\n")
    brief.write_text("[plan](obsidian://open?vault=trove&file=Plan(2026(Q1)))\n")

    assert vault_notes.of_brief(CHANNEL, [vault]) == set()


def test_a_link_with_a_title_still_grants_its_note(vault, brief):
    brief.write_text('[plan](obsidian://open?vault=trove&file=Plans%2Flaunch "the plan")\n')

    assert vault_notes.of_brief(CHANNEL, [vault]) == {vault_notes.Note("trove", "Plans/launch.md")}


def test_a_link_with_an_unencoded_space_grants_nothing_shorter(vault, brief):
    brief.write_text("[plan](obsidian://open?vault=trove&file=Plans/launch extra)\n")

    assert vault_notes.of_brief(CHANNEL, [vault]) == set()
