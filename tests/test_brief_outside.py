"""`outside`: a status that names who has the next move, with `review` read as its alias."""

import pytest

from lemonaid import status_registry
from lemonaid.brief import check, hand_edit, lemon_table, now, status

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
