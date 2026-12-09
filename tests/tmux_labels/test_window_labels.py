"""One line of the label client's window listing, as the inputs a label is made from."""

from lemonaid.front_end.tmux import window_labels


def test_a_listed_window_carries_its_panes_identity_and_a_title_with_tabs():
    line = "@4\t\t/work\tclaude.exe\t4242\t%407\t1794836709\t✳ fix\tthe\tparser"

    assert window_labels.parse(line) == window_labels.Window(
        window_id="@4",
        pane_path="",
        pane_current_path="/work",
        command="claude.exe",
        pane_pid="4242",
        pane_id="%407",
        server_start="1794836709",
        title="✳ fix\tthe\tparser",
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


def test_a_lemons_name_is_set_beside_its_labels_and_unset_without_one():
    labels = window_labels.Labels("in'active", "active", True)

    named = window_labels.set_commands("@4", labels, "CoverFun")
    unnamed = window_labels.set_commands("@4", labels, "")

    assert named == (
        "set-option -w -t @4 @lemonaid_label 'in'\\''active'",
        "set-option -w -t @4 @lemonaid_label_current 'active'",
        "set-option -w -t @4 @lemonaid_lemon 'CoverFun'",
    )
    assert unnamed == (*named[:2], "set-option -w -u -t @4 @lemonaid_lemon")
