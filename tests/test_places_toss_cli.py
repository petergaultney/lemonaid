"""The confirmation, and the two flags that skip parts of it.

`--yes` skips the prompt; `--force` overrides an inspect hook that reports work.
They are separate because an agent should be able to tear down unattended without
also being able to throw away work that hasn't been pushed.
"""

import argparse
import json

import pytest

from lemonaid.config import Config, PlaceRoot, PlacesConfig
from lemonaid.places import ownership, self_install, target, toss_cli, toss_preview


def _args(**kwargs) -> argparse.Namespace:
    return argparse.Namespace(
        **{"key": None, "yes": False, "force": False, "json": False, "dry_run": False, **kwargs}
    )


def _place(tmp_path, key: str, root: PlaceRoot | None = None) -> ownership.Place:
    directory = tmp_path / key
    directory.mkdir(parents=True, exist_ok=True)

    return ownership.Place(
        key, root or PlaceRoot(path=tmp_path, destroy="release {key}"), directory
    )


def _target(
    session: str, places: list[ownership.Place], partial: dict | None = None
) -> target.TossTarget:
    place = places[0] if places else None
    windows = {"@1": [_pane(session, "@1", "%1")], "@2": [_pane(session, "@2", "%2")]}

    return target.TossTarget(session, places, place, windows if session else {}, partial or {}, [])


def _pane(session: str, window: str, pane: str) -> ownership.Pane:
    return ownership.Pane(session, window, pane, None)


def _no_escape_plan(monkeypatch) -> None:
    monkeypatch.setattr(toss_preview.escape, "preview", lambda session: ([], ""))
    monkeypatch.setattr(toss_preview.windows, "plan_client_moves", lambda doomed: ([], ""))


def _resolves_to(monkeypatch, doomed: target.TossTarget | None, why_not: str = "") -> list:
    monkeypatch.setattr(toss_cli, "load_config", lambda: Config(places=PlacesConfig()))
    monkeypatch.setattr(
        target, "resolve_toss_target", lambda config, key, unattended=False: (doomed, why_not)
    )
    monkeypatch.setattr(
        target, "changed_since", lambda config, key, planned, unattended=False, closed_ok=False: ""
    )
    monkeypatch.setattr(toss_cli.toss_warning, "affected", lambda doomed: [])
    tossed: list = []
    monkeypatch.setattr(toss_cli.teardown, "toss", lambda *a, **kw: tossed.append((a, kw)) or None)

    return tossed


def test_confirmation_is_required_by_default(monkeypatch, tmp_path, capsys):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    assert not tossed
    assert "Nothing was torn down" in capsys.readouterr().err


def test_enter_accepts_a_routine_toss(monkeypatch, tmp_path):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "")

    toss_cli.cmd_toss(_args())

    assert len(tossed) == 1
    assert prompts == ["close it and release the directories? [Y/n] "]


@pytest.mark.parametrize("unusual", ["awaiting", "work", "kept", "partial", "left_open", "gone"])
def test_enter_cancels_an_unusual_toss(monkeypatch, tmp_path, unusual):
    place = _place(tmp_path, "feat")
    doomed = _target("work", [place])
    args = _args()
    if unusual == "work":
        args.force = True
    elif unusual == "kept":
        doomed = doomed._replace(kept=("place lookup skipped",))
    elif unusual == "partial":
        partial = {"@4": [_pane("shared", "@4", "%4")]}
        doomed = _target("", [place], partial)
    elif unusual == "left_open":
        doomed = doomed._replace(left_open=["protected:@7"])
    else:
        doomed = _target("work", [ownership.Place("feat", place.root, tmp_path / "gone")])

    tossed = _resolves_to(monkeypatch, doomed)
    if unusual == "awaiting":
        monkeypatch.setattr(
            toss_cli.toss_warning, "affected", lambda target: [("ready lemon", "merge")]
        )
    elif unusual == "work":
        monkeypatch.setattr(toss_cli.teardown, "concerns", lambda target: ["unpushed commits"])
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "")

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(args)

    assert not tossed
    assert prompts[0].endswith("[y/N] ")


def test_confirming_tears_down(monkeypatch, tmp_path):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr("builtins.input", lambda prompt: "y")

    toss_cli.cmd_toss(_args())

    assert len(tossed) == 1


def test_the_set_is_shown_before_the_prompt(monkeypatch, tmp_path, capsys):
    """The list is the decision - you look at it and know whether it's right."""
    doomed = _target("stacked", [_place(tmp_path, "base"), _place(tmp_path, "on-top")])
    _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    err = capsys.readouterr().err
    assert "workspace 'stacked'" in err
    assert "session 'stacked' closes (2 windows)" in err


def test_yes_skips_the_prompt(monkeypatch, tmp_path):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)

    def _no_input(prompt):  # pragma: no cover - reached only on a regression
        raise AssertionError("should not have prompted")

    monkeypatch.setattr("builtins.input", _no_input)

    toss_cli.cmd_toss(_args(yes=True))

    assert len(tossed) == 1


def test_json_with_yes_tears_down_without_prompting(monkeypatch, tmp_path):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)

    def _no_input(prompt):  # pragma: no cover - reached only on a regression
        raise AssertionError("should not have prompted")

    monkeypatch.setattr("builtins.input", _no_input)

    toss_cli.cmd_toss(_args(json=True, yes=True))

    assert len(tossed) == 1


def test_json_alone_closes_nothing_and_errors(monkeypatch, tmp_path, capsys):
    tossed = _resolves_to(monkeypatch, _target("work", [_place(tmp_path, "feat")]))
    _no_escape_plan(monkeypatch)

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(json=True))

    captured = capsys.readouterr()
    reported = json.loads(captured.out)
    assert not tossed
    assert stop.value.code == 2
    assert "Pass --yes to tear down" in captured.err
    assert reported["dry_run"] is True
    assert reported["would_proceed"] is True
    assert reported["session"] == "work"
    assert reported["closed_windows"] == ["@1", "@2"]


def test_dry_run_closes_nothing_and_says_what_would_close(monkeypatch, tmp_path, capsys):
    tossed = _resolves_to(monkeypatch, _target("work", [_place(tmp_path, "feat")]))
    _no_escape_plan(monkeypatch)

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True))

    out = capsys.readouterr().out
    assert not tossed
    assert stop.value.code == 0
    assert "session 'work' closes (2 windows)" in out
    assert "A real toss would proceed." in out
    assert "run it again with --yes" in out


def test_dry_run_with_yes_still_closes_nothing(monkeypatch, tmp_path):
    tossed = _resolves_to(monkeypatch, _target("work", [_place(tmp_path, "feat")]))
    _no_escape_plan(monkeypatch)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(dry_run=True, yes=True))

    assert not tossed


def test_dry_run_reports_unfinished_work_as_a_refusal(monkeypatch, tmp_path, capsys):
    place = _place(tmp_path, "feat")
    tossed = _resolves_to(monkeypatch, _target("work", [place]))
    _no_escape_plan(monkeypatch)
    monkeypatch.setattr(toss_cli.teardown, "concerns", lambda p: ["3 unpushed commits"])

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True, json=True))

    reported = json.loads(capsys.readouterr().out)
    assert not tossed
    assert stop.value.code == 1
    assert reported["would_proceed"] is False
    assert "3 unpushed commits" in reported["refusals"][0]


def test_dry_run_with_force_does_not_refuse_unfinished_work(monkeypatch, tmp_path, capsys):
    _resolves_to(monkeypatch, _target("work", [_place(tmp_path, "feat")]))
    _no_escape_plan(monkeypatch)
    monkeypatch.setattr(toss_cli.teardown, "concerns", lambda p: ["3 unpushed commits"])

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True, force=True))

    assert stop.value.code == 0


def test_dry_run_reports_attached_clients_and_a_stranded_one(monkeypatch, tmp_path, capsys):
    _resolves_to(monkeypatch, _target("work", [_place(tmp_path, "feat")]))
    monkeypatch.setattr(toss_preview.escape, "preview", lambda session: ([("c1", "other")], ""))

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(dry_run=True, json=True))

    reported = json.loads(capsys.readouterr().out)
    assert reported["clients"] == [{"client": "c1", "moves_to": "other"}]

    monkeypatch.setattr(
        toss_preview.escape, "preview", lambda session: ([], "Nowhere to switch c1 to")
    )

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True, json=True))

    assert stop.value.code == 1
    assert json.loads(capsys.readouterr().out)["refusals"] == ["Nowhere to switch c1 to"]


def test_dry_run_of_an_unresolvable_target_is_a_refusal(monkeypatch, capsys):
    _resolves_to(monkeypatch, None, "No such place")

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True))

    assert stop.value.code == 1
    assert "refused: No such place" in capsys.readouterr().out


def test_json_reports_what_closed(monkeypatch, tmp_path, capsys):
    doomed = _target("work", [_place(tmp_path, "feat")])
    _resolves_to(monkeypatch, doomed)

    toss_cli.cmd_toss(_args(json=True, yes=True))

    reported = json.loads(capsys.readouterr().out)
    assert reported == {
        "session": "work",
        "released": ["feat"],
        "kept": [],
        "left_running": [],
        "error": None,
        "place": "feat",
        "closed_windows": ["@1", "@2"],
        "session_closed": True,
    }


def test_session_only_confirmation_says_work_was_not_inspected(monkeypatch, capsys):
    doomed = _target("notes", [])
    tossed = _resolves_to(monkeypatch, doomed)
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "y")

    toss_cli.cmd_toss(_args(key="notes"))

    assert tossed[0][0][1] == []
    assert "workspace 'notes'" in capsys.readouterr().err
    assert prompts == ["close this workspace? [Y/n] "]


def test_session_only_json_reports_no_released_place(monkeypatch, capsys):
    _resolves_to(monkeypatch, _target("notes", []))

    toss_cli.cmd_toss(_args(key="notes", json=True, yes=True))

    reported = json.loads(capsys.readouterr().out)
    assert reported["place"] is None
    assert reported["released"] == []
    assert reported["session_closed"] is True


def test_json_lists_windows_closed_on_their_own(monkeypatch, tmp_path, capsys):
    partial = {"@4": [_pane("katamari", "@4", "%4")], "@7": [_pane("katamari", "@7", "%7")]}
    tossed = _resolves_to(monkeypatch, _target("", [_place(tmp_path, "feat")], partial))

    toss_cli.cmd_toss(_args(json=True, yes=True))

    reported = json.loads(capsys.readouterr().out)
    assert reported["session"] == ""
    assert reported["session_closed"] is False
    assert reported["closed_windows"] == ["@4", "@7"]
    assert tossed[0][0][2] == partial  # teardown gets the planned panes to check against


def test_windows_closing_in_a_surviving_session_are_shown_with_their_session(
    monkeypatch, tmp_path, capsys
):
    partial = {"@4": [_pane("katamari", "@4", "%4")], "@7": [_pane("katamari", "@7", "%7")]}
    _resolves_to(monkeypatch, _target("", [_place(tmp_path, "feat")], partial))
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "n")

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    err = capsys.readouterr().err
    assert "place 'feat'" in err
    assert "2 windows in 'katamari' close (@4, @7); the session stays" in err
    assert prompts == ["close 2 windows and release the place? [y/N] "]


def test_json_for_a_place_with_no_session_closes_nothing(monkeypatch, tmp_path, capsys):
    _resolves_to(monkeypatch, _target("", [_place(tmp_path, "idle")]))

    toss_cli.cmd_toss(_args(json=True, yes=True))

    reported = json.loads(capsys.readouterr().out)
    assert reported["session_closed"] is False
    assert reported["closed_windows"] == []
    assert reported["place"] == "idle"


def test_windows_left_open_elsewhere_are_shown(monkeypatch, tmp_path, capsys):
    """They end up in a released directory, which the person confirming should know."""
    place = _place(tmp_path, "feat")
    doomed = target.TossTarget("feat", [place], place, {"@1": []}, {}, ["hq:@7"])
    _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    assert "window hq:@7 stays open" in capsys.readouterr().err


def test_unfinished_work_blocks_even_with_yes(monkeypatch, tmp_path, capsys):
    """--yes means don't ask, not throw away work I haven't pushed."""
    dirty = PlaceRoot(path=tmp_path, destroy="release {key}", inspect="echo 2 unpushed")
    doomed = _target("work", [_place(tmp_path, "feat", dirty)])
    tossed = _resolves_to(monkeypatch, doomed)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(yes=True))

    assert not tossed
    assert "unfinished work" in capsys.readouterr().err


def test_force_overrides_unfinished_work(monkeypatch, tmp_path):
    dirty = PlaceRoot(path=tmp_path, destroy="release {key}", inspect="echo 2 unpushed")
    doomed = _target("work", [_place(tmp_path, "feat", dirty)])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr("builtins.input", lambda prompt: "y")

    toss_cli.cmd_toss(_args(force=True))

    assert len(tossed) == 1


def test_unfinished_work_that_appears_during_the_prompt_tears_nothing_down(
    monkeypatch, tmp_path, capsys
):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr(toss_cli.teardown, "concerns", lambda place: [])

    def answer(prompt):
        monkeypatch.setattr(toss_cli.teardown, "concerns", lambda place: ["1 uncommitted"])
        return "y"

    monkeypatch.setattr("builtins.input", answer)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    assert not tossed
    assert "more to lose than you confirmed (1 uncommitted)" in capsys.readouterr().err


def test_editable_install_refuses_to_release_its_source(monkeypatch, tmp_path, capsys):
    place = _place(tmp_path, "checkout")
    doomed = _target("work", [place])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr(self_install, "editable_install_source", lambda: place.directory)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(yes=True))

    assert not tossed
    assert "installed lemonaid is editable" in capsys.readouterr().err


@pytest.mark.parametrize("source", ["unrelated", None])
def test_unrelated_or_non_editable_install_allows_release(monkeypatch, tmp_path, source):
    place = _place(tmp_path, "checkout")
    doomed = _target("work", [place])
    tossed = _resolves_to(monkeypatch, doomed)
    resolved_source = tmp_path / "other-checkout" if source else None
    monkeypatch.setattr(self_install, "editable_install_source", lambda: resolved_source)
    monkeypatch.setattr("builtins.input", lambda prompt: "y")

    toss_cli.cmd_toss(_args())

    assert len(tossed) == 1


@pytest.mark.parametrize("flags", [{"force": True}, {"json": True, "yes": True}])
def test_flags_do_not_bypass_editable_install_refusal(monkeypatch, tmp_path, capsys, flags):
    place = _place(tmp_path, "checkout")
    doomed = _target("work", [place])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr(self_install, "editable_install_source", lambda: place.directory)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(**flags))

    assert not tossed
    assert "installed lemonaid is editable" in capsys.readouterr().err


def test_editable_install_appearing_during_confirmation_is_caught(monkeypatch, tmp_path, capsys):
    place = _place(tmp_path, "checkout")
    doomed = _target("work", [place])
    tossed = _resolves_to(monkeypatch, doomed)
    source = None

    def _install_source():
        return source

    def _confirm(prompt):
        nonlocal source
        source = place.directory
        return "y"

    monkeypatch.setattr(self_install, "editable_install_source", _install_source)
    monkeypatch.setattr("builtins.input", _confirm)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    assert not tossed
    assert "installed lemonaid is editable" in capsys.readouterr().err


def test_an_unresolvable_target_exits_with_the_reason(monkeypatch, capsys):
    _resolves_to(monkeypatch, None, "Not inside tmux")

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    assert "Not inside tmux" in capsys.readouterr().err


def test_a_gone_place_is_labeled_rather_than_hidden(monkeypatch, tmp_path, capsys):
    gone = ownership.Place("vanished", PlaceRoot(path=tmp_path, destroy="r {key}"), tmp_path / "x")
    _resolves_to(monkeypatch, _target("ghost", [gone]))
    monkeypatch.setattr("builtins.input", lambda prompt: "y")

    toss_cli.cmd_toss(_args())

    assert "already gone" in capsys.readouterr().err


def test_declining_at_the_prompt_by_eof_tears_nothing_down(monkeypatch, tmp_path):
    """Ctrl-D at the prompt is a no, not a yes."""
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)

    def _eof(prompt):
        raise EOFError

    monkeypatch.setattr("builtins.input", _eof)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    assert not tossed


def test_a_plan_that_changed_during_the_prompt_tears_nothing_down(monkeypatch, tmp_path, capsys):
    """The person confirmed what they saw; if tmux no longer matches it, stop."""
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr(
        target,
        "changed_since",
        lambda config,
        key,
        planned,
        unattended=False,
        closed_ok=False: "The layout changed; nothing was closed.",
    )
    monkeypatch.setattr("builtins.input", lambda prompt: "y")

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args())

    assert not tossed
    assert "The layout changed" in capsys.readouterr().err


@pytest.mark.parametrize("flags", [{"json": True, "yes": True}, {"yes": True}, {}])
def test_skipping_the_prompt_resolves_unattended(monkeypatch, tmp_path, flags):
    """Either flag means no one is at a prompt, which tightens a bare toss of your own session."""
    seen = {}

    def _resolve(config, key, unattended=False):
        seen["unattended"] = unattended
        return None, "refused"

    monkeypatch.setattr(toss_cli, "load_config", lambda: Config(places=PlacesConfig()))
    monkeypatch.setattr(target, "resolve_toss_target", _resolve)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(**flags))

    assert seen["unattended"] is bool(flags)


def test_duplicate_keys_across_roots_preserve_each_inspect_result(monkeypatch, tmp_path, capsys):
    first = tmp_path / "a"
    second = tmp_path / "b"
    dirty = PlaceRoot(path=first, destroy="release {key}", inspect="echo unpushed")
    clean = PlaceRoot(path=second, destroy="release {key}", inspect="true")
    places = [_place(first, "feat", dirty), _place(second, "feat", clean)]
    doomed = _target("work", places)
    tossed = _resolves_to(monkeypatch, doomed)

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(yes=True))

    assert not tossed
    assert f"feat ({first}): unpushed" in capsys.readouterr().err
    lines = toss_cli._describe(doomed, {})
    assert f"  feat ({first})" in lines
    assert f"  feat ({second})" in lines


def _no_window_plan(monkeypatch, moves=(), error="") -> None:
    monkeypatch.setattr(
        toss_preview.windows, "plan_client_moves", lambda doomed: (list(moves), error)
    )


def test_dry_run_of_a_partial_only_toss_reports_window_clients(monkeypatch, tmp_path, capsys):
    partial = {"@4": [_pane("katamari", "@4", "%4")]}
    _resolves_to(monkeypatch, _target("", [_place(tmp_path, "feat")], partial))
    _no_window_plan(monkeypatch, [("c1", "@1")])

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True, json=True))

    assert stop.value.code == 0
    assert json.loads(capsys.readouterr().out)["clients"] == [{"client": "c1", "moves_to": "@1"}]


def test_dry_run_refuses_when_window_clients_cannot_be_planned(monkeypatch, tmp_path, capsys):
    partial = {"@4": [_pane("katamari", "@4", "%4")]}
    _resolves_to(monkeypatch, _target("", [_place(tmp_path, "feat")], partial))
    _no_window_plan(monkeypatch, error="Could not tell who is looking")

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True, json=True))

    assert stop.value.code == 1
    assert json.loads(capsys.readouterr().out)["refusals"] == ["Could not tell who is looking"]


def test_dry_run_of_a_mixed_toss_combines_both_plans(monkeypatch, tmp_path, capsys):
    partial = {"@9": [_pane("other", "@9", "%9")]}
    _resolves_to(monkeypatch, _target("work", [_place(tmp_path, "feat")], partial))
    monkeypatch.setattr(toss_preview.escape, "preview", lambda s: ([("c1", "other")], ""))
    _no_window_plan(monkeypatch, [("c2", "@1")])

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(dry_run=True, json=True))

    clients = json.loads(capsys.readouterr().out)["clients"]
    assert [c["client"] for c in clients] == ["c1", "c2"]


def test_dry_run_json_succeeds_and_reminds_that_yes_applies_it(monkeypatch, tmp_path, capsys):
    tossed = _resolves_to(monkeypatch, _target("work", [_place(tmp_path, "feat")]))
    _no_escape_plan(monkeypatch)

    with pytest.raises(SystemExit) as stop:
        toss_cli.cmd_toss(_args(dry_run=True, json=True))

    captured = capsys.readouterr()
    assert not tossed
    assert stop.value.code == 0
    assert "--yes" in json.loads(captured.out)["hint"]
    assert "run it again with --yes" in captured.err


def test_a_toss_is_audited_with_its_flags_and_outcome(monkeypatch, tmp_path):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)
    recorded: list = []
    monkeypatch.setattr(toss_cli.audit, "record", lambda *a, **kw: recorded.append((a, kw)))
    who = {"who": "sam", "via": "tty", "pid": 42, "tty": "ttys001"}
    monkeypatch.setattr(toss_cli.audit.actor, "caller", lambda: who)

    toss_cli.cmd_toss(_args(yes=True))

    [(action, outcome), kw] = [recorded[0][0], recorded[0][1]]
    assert (action, outcome) == ("toss", "tearing-down")
    assert len(recorded) == 1
    assert kw["key"] == "feat" and kw["session"] == "work" and kw["flags"] == ["--yes"]
    assert kw["who"] == who
    assert tossed[0][1]["requester"] == "sam via=tty pid=42 tty=ttys001"


def test_a_refused_toss_is_audited_with_its_reason(monkeypatch):
    _resolves_to(monkeypatch, None, "no such place")
    recorded: list = []
    monkeypatch.setattr(toss_cli.audit, "record", lambda *a, **kw: recorded.append((a, kw)))

    with pytest.raises(SystemExit):
        toss_cli.cmd_toss(_args(key="x", yes=True))

    assert recorded == [
        (
            ("toss", "refused"),
            {
                "key": "x",
                "directory": "",
                "session": "",
                "flags": ["--yes"],
                "reason": "no such place",
                "who": {},
            },
        )
    ]


def test_a_former_holder_is_named_before_and_after_the_answer(monkeypatch, tmp_path, capsys):
    doomed = _target("work", [_place(tmp_path, "feat")])
    tossed = _resolves_to(monkeypatch, doomed)
    monkeypatch.setattr(
        toss_cli.former_lemons,
        "find",
        lambda doomed: [toss_cli.former_lemons.Former("codex:old", "old", "other", "Ada.work")],
    )
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "y")

    toss_cli.cmd_toss(_args())

    assert prompts == ["close it and release the directories? [y/N] "]
    assert "old (codex:old) in session 'other' held Ada.work's brief" in capsys.readouterr().err

    toss_cli.cmd_toss(_args(yes=True, json=True))

    assert len(tossed) == 2
    assert json.loads(capsys.readouterr().out)["left_running"] == [
        "old (codex:old) in session 'other' held Ada.work's brief before and is still running;"
        " the toss leaves it"
    ]
