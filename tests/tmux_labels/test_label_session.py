"""Which listings a line of tmux's control output calls for, and which windows to relabel."""

import pytest

from lemonaid.front_end.tmux import label_session, pane_lemons, pane_state, window_labels

_LABELS = f"%subscription-changed {window_labels.SUBSCRIPTION} $1 @2 1 %3 : x"
_PANES = f"%subscription-changed {pane_state.SUBSCRIPTION} $1 @2 1 %3 : x"


@pytest.mark.parametrize(
    "line", ["%session-window-changed $1 @2", "%client-session-changed /dev/ttys001 $1 work"]
)
def test_a_window_switch_lists_the_windows_only_with_a_lemon_label_set(line):
    assert label_session.listings_for(line, keeps_panes=False, labels_lemons=True) == {"windows"}
    assert label_session.listings_for(line, keeps_panes=False, labels_lemons=False) == set()
    assert label_session.listings_for(line, keeps_panes=True, labels_lemons=False) == {"panes"}
    assert label_session.listings_for(line, keeps_panes=True, labels_lemons=True) == {
        "panes",
        "windows",
    }


def test_an_active_pane_change_is_a_switch():
    line = "%window-pane-changed @2 %3"

    assert label_session.listings_for(line, keeps_panes=False, labels_lemons=True) == {"windows"}


def test_a_layout_change_never_lists_the_windows():
    line = "%layout-change @2 b25d,80x24,0,0,3 b25d,80x24,0,0,3 *"

    assert label_session.listings_for(line, keeps_panes=True, labels_lemons=True) == {"panes"}
    assert label_session.listings_for(line, keeps_panes=False, labels_lemons=True) == set()


def test_a_label_input_change_lists_the_windows_either_way():
    for labels_lemons in (True, False):
        assert label_session.listings_for(_LABELS, True, labels_lemons) == {"windows"}


def test_pane_changes_are_listed_only_when_pane_state_is_kept():
    assert label_session.listings_for(_PANES, keeps_panes=True, labels_lemons=True) == {"panes"}
    assert label_session.listings_for(_PANES, keeps_panes=False, labels_lemons=True) == set()


def test_other_output_calls_for_nothing():
    for line in ("%output %3 hello", "%begin 1 2 0", ""):
        assert label_session.listings_for(line, keeps_panes=True, labels_lemons=True) == set()


def _window(window_id: str, command: str = "claude") -> window_labels.Window:
    return window_labels.Window(window_id, "", "/work", command, "41", "%7", "1794836709", "")


def _lemon(name: str, model: str = "claude-opus-5-5") -> pane_lemons.Lemon:
    return pane_lemons.Lemon(name, "tab-labels", model, "")


def test_only_windows_whose_label_inputs_or_lemon_changed_are_stale():
    labelled: label_session.Labelled = {
        "@1": (_window("@1"), None),
        "@2": (_window("@2"), _lemon("CoverFun")),
        "@3": (_window("@3"), _lemon("SkullHen")),
        "@4": (_window("@4"), None),
        "@6": (_window("@6"), _lemon("FlowFox")),
    }
    listed: label_session.Labelled = {
        "@1": (_window("@1"), _lemon("AuditInk")),  # lemon gained
        "@2": (_window("@2"), None),  # lemon lost, as when its brief is detached
        "@3": (_window("@3", "zsh"), _lemon("SkullHen")),  # label inputs changed
        "@4": (_window("@4"), None),  # nothing changed
        "@5": (_window("@5"), None),  # a new window
        "@6": (_window("@6"), _lemon("FlowFox", "claude-sonnet-5-5")),  # its model changed
    }

    assert label_session.stale(labelled, listed) == ["@1", "@2", "@3", "@5", "@6"]
    assert label_session.stale(listed, listed) == []
