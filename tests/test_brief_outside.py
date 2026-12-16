"""`outside`: a status that names who has the next move, with `review` read as its alias."""

import pytest

from lemonaid import status_registry
from lemonaid.brief import check, hand_edit, lemon_table, now, status
from lemonaid.inbox.tui.rows import brief_cards

_WAITING = "## Now\n\n### Waiting on\n\n- Caleb: changes on #674\n"


def test_the_party_is_the_label_before_the_colon():
    assert now.outside_party("- Caleb: changes on #674") == "Caleb"
    assert now.outside_party("- **Maintainers**: reply on the issue\n- CI") == "Maintainers"
    assert now.outside_party("Caleb: changes on #674 (+1 more)") == "Caleb"


@pytest.mark.parametrize("waiting_on", ["", "- changes on #674", "- CI"])
def test_no_party_without_a_label(waiting_on):
    assert now.outside_party(waiting_on) == ""


def test_outside_without_a_named_party_fails_check():
    text = "# T\n\nStatus: outside\n\n## Now\n\n- working\n"

    assert any("names who has the next move" in p for p in check.structure(text))
    assert not any(
        "names who" in p for p in check.structure(f"# T\n\nStatus: outside\n\n{_WAITING}")
    )


def test_review_is_read_as_outside():
    text = f"# T\n\nStatus: review\n\n{_WAITING}"

    assert status.split(text).status == "outside"
    assert check.structure(text) == []
    assert status_registry.canonical("review") == "outside"


def test_a_config_entry_named_review_changes_outside():
    found = {s.name: s for s in status_registry.parse([{"name": "review", "color": "#123456"}])}

    assert found["outside"].fill == "#123456"
    assert "review" not in found


def test_a_lemons_row_watching_review_still_parses_as_outside():
    rows, problems = lemon_table.parse(
        ["| Lemon | Purpose | Watch |", "|---|---|---|", "| claude:other | follow | review, done |"]
    )

    assert problems == []
    assert rows[0].watch == ("outside", "done")


def test_the_hand_editor_accepts_review():
    assert hand_edit._status_error("# T\n\nStatus: review\n", "# T\n") == ""


@pytest.mark.parametrize(
    "waiting_on",
    [
        "- Ada Lee to respond to the [finalization timing](https://example.com/a:b)",
        "- Ada Lee to reply on https://example.com/thread",
        "- Ada Lee has the next review pass on the proposal: soon",
    ],
)
def test_a_colon_in_a_link_or_prose_names_no_one(waiting_on):
    assert now.outside_party(waiting_on) == ""


def test_a_link_around_the_name_is_the_name():
    assert now.outside_party("- [Ada](https://example.com/a:b): review") == "Ada"


def test_a_party_that_does_not_fit_is_cut_to_its_first_name():
    assert now.short_party("Ada Lovelace", 12) == "Ada Lovelace"
    assert now.short_party("Ada Lovelace", 8) == "Ada"
    assert now.short_party("Maximilian Ng", 8) == "Maxim..."


def _card(waiting_on: str, status: str = "outside") -> brief_cards.CardBrief:
    return brief_cards.CardBrief(status, waiting_on, 0.0, "", "Needs", "", "")


def test_a_card_shows_the_party_in_place_of_the_word():
    card = _card("Ada Lovelace: review")

    assert card.age(0.0).startswith("Ada Lovelace ")
    assert "outside" not in card.age(0.0)


def test_a_card_cuts_a_long_party_to_its_first_name():
    assert _card("Maximilian Ng: review").age(0.0).startswith("Maximilian ")
    assert _card("Bartholomew-Alexander Ng: review").age(0.0).startswith("Bartholom... ")


def test_a_card_keeps_the_word_without_a_party_and_for_other_statuses():
    assert _card("- CI").age(0.0).startswith("outside ")
    assert _card("Ada: review", "merge").age(0.0).startswith("merge ")


@pytest.mark.parametrize(
    ("waiting_on", "party"),
    [
        ("- [Ada](https://example.com/Ada_(name)): review", "Ada"),
        ('- [Ada](https://example.com/a "Ada: Lovelace"): review', "Ada"),
        ("- [Platform: Release](https://example.com): review", "Platform: Release"),
    ],
)
def test_a_link_is_flattened_only_after_the_name_is_found(waiting_on, party):
    assert now.outside_party(waiting_on) == party


def test_a_party_is_measured_in_terminal_cells():
    ming = "\u9673\u5c0f\u660e"

    assert now.short_party(ming, 6) == ming
    assert now.short_party(f"{ming}{ming} {ming}", 12) == ming + ming
    assert now.short_party(f"{ming}{ming}{ming} {ming}", 12) == ming + "\u9673..."
