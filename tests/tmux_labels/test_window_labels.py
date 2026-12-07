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

    inactive, active = window_labels.labels(window, (), lambda harness: f"CoverFun on {harness}")

    assert inactive == active == "CoverFun on claude"
    assert "CoverFun" not in window_labels.labels(window, ())[0]
