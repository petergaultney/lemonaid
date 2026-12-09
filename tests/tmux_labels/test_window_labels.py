"""One line of the label client's window listing, as the inputs a label is made from."""

import pytest

from lemonaid.front_end.tmux import window_labels


def test_a_listed_window_carries_its_panes_identity_its_lemon_mark_and_a_title_with_tabs():
    line = "@4\t\t/work\tclaude.exe\t4242\t%407\t1794836709\tCoverFun\t✳ fix\tthe\tparser"

    assert window_labels.parse(line) == window_labels.Listed(
        window_labels.Window(
            window_id="@4",
            pane_path="",
            pane_current_path="/work",
            command="claude.exe",
            pane_pid="4242",
            pane_id="%407",
            server_start="1794836709",
            title="✳ fix\tthe\tparser",
        ),
        lemon_mark="CoverFun",
    )


def test_a_line_that_is_not_a_window_is_skipped():
    assert window_labels.parse("@4\t\t/work\tzsh\t4242\ttitle") is None
    assert window_labels.parse("") is None


def test_a_lemons_label_is_the_label_of_its_window():
    window = window_labels.Window("@4", "", "/work", "claude.exe", "", "%407", "1794836709", "")

    labels = window_labels.labels(window, (), lambda harness: f"CoverFun on {harness}")

    assert labels == window_labels.Labels("CoverFun on claude", "CoverFun on claude", True)
    assert "CoverFun" not in window_labels.labels(window, ()).inactive


def test_labels_are_not_the_labellers_when_it_gives_none_or_the_pane_runs_no_harness():
    harness = window_labels.Window("@4", "", "/work", "claude.exe", "", "%407", "1794836709", "")
    shell = window_labels.Window("@5", "", "/work", "zsh", "", "%408", "1794836709", "")

    blank = window_labels.labels(harness, (), lambda _: None)
    not_asked = window_labels.labels(shell, (), lambda harness: f"CoverFun on {harness}")
    no_labeller = window_labels.labels(harness, ())

    assert not blank.from_labeller and "claude" in blank.inactive
    assert not not_asked.from_labeller and "CoverFun" not in not_asked.inactive
    assert not no_labeller.from_labeller


_LABELS_COMMANDS = [
    "set-option -w -t @4 @lemonaid_label 'in'\\''active'",
    "set-option -w -t @4 @lemonaid_label_current 'active'",
]


def test_a_lemons_mark_is_set_after_its_labels():
    labels = window_labels.Labels("in'active", "active", True)

    commands = window_labels.set_commands("@4", labels, "CoverFun", "")

    assert commands == [*_LABELS_COMMANDS, "set-option -w -t @4 @lemonaid_lemon 'CoverFun'"]


def test_a_lemons_mark_is_unset_before_its_labels():
    labels = window_labels.Labels("in'active", "active", False)

    commands = window_labels.set_commands("@4", labels, "", "CoverFun")

    assert commands == ["set-option -w -u -t @4 @lemonaid_lemon", *_LABELS_COMMANDS]


def test_a_replaced_lemons_mark_is_unset_before_the_labels_and_the_new_one_set_after():
    labels = window_labels.Labels("in'active", "active", True)

    commands = window_labels.set_commands("@4", labels, "SkullHen", "CoverFun")

    assert commands == [
        "set-option -w -u -t @4 @lemonaid_lemon",
        *_LABELS_COMMANDS,
        "set-option -w -t @4 @lemonaid_lemon 'SkullHen'",
    ]


@pytest.mark.parametrize("lemon_name", ["", "CoverFun"])
def test_a_mark_that_is_already_right_is_not_written(lemon_name):
    labels = window_labels.Labels("in'active", "active", bool(lemon_name))

    assert window_labels.set_commands("@4", labels, lemon_name, lemon_name) == _LABELS_COMMANDS
