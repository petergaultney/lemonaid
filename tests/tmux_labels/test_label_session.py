"""Which listings a line of tmux's control output calls for, and which windows to relabel."""

from types import SimpleNamespace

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


class _Stdin:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def write(self, text: str) -> None:
        self.lines.extend(text.splitlines())

    def flush(self) -> None:
        pass


class _Process:
    def __init__(self) -> None:
        self.stdin = _Stdin()


def _listing(window_id: str, lemon_mark: str) -> str:
    return f"{window_id}\t\t/work\tclaude\t41\t%7\t1794836709\t{lemon_mark}\t"


def _session(monkeypatch, template: str, lemons: dict) -> label_session.Session:
    config = label_session.TmuxWindowConfig(lemon_label=template)
    monkeypatch.setattr(label_session, "load_config", lambda: SimpleNamespace(tmux_window=config))
    monkeypatch.setattr(label_session.pane_lemons, "read", lambda socket: lemons)
    return label_session.Session(_Process(), "/tmp/sock")  # type: ignore[arg-type]


def test_a_lemon_that_loses_its_label_is_unmarked_before_it_is_relabelled(monkeypatch):
    session = _session(monkeypatch, "🍋 {name}", {})

    session.relabel([_listing("@2", "CoverFun")])  # its brief was detached

    assert session.process.stdin.lines[0] == "set-option -w -u -t @2 @lemonaid_lemon"
    assert "🍋" not in "".join(session.process.stdin.lines)
    assert len(session.process.stdin.lines) == 3


def test_a_lemon_that_gains_its_label_is_marked_after_it_is_relabelled(monkeypatch):
    lemons = {("%7", "1794836709"): _lemon("CoverFun")}
    session = _session(monkeypatch, "🍋 {name}", lemons)

    session.relabel([_listing("@2", "")])

    assert "🍋 CoverFun" in session.process.stdin.lines[0]
    assert session.process.stdin.lines[2] == "set-option -w -t @2 @lemonaid_lemon 'CoverFun'"


def test_an_unmarked_window_with_no_template_gets_only_its_labels(monkeypatch):
    session = _session(monkeypatch, "", {})

    session.relabel([_listing("@2", "")])

    assert [line.split()[4] for line in session.process.stdin.lines] == [
        window_labels.LABEL,
        window_labels.CURRENT_LABEL,
    ]


def test_a_lemon_replaced_by_another_is_unmarked_before_it_is_relabelled(monkeypatch):
    lemons = {("%7", "1794836709"): _lemon("SkullHen")}
    session = _session(monkeypatch, "🍋 {name}", lemons)

    session.relabel([_listing("@2", "CoverFun")])  # its brief was replaced

    lines = session.process.stdin.lines
    assert lines[0] == "set-option -w -u -t @2 @lemonaid_lemon"
    assert "🍋 SkullHen" in lines[1] and "🍋 SkullHen" in lines[2]
    assert lines[3] == "set-option -w -t @2 @lemonaid_lemon 'SkullHen'"
