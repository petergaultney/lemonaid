"""A toss confirmed outside a terminal goes ahead over unfinished work, and still stops at what
`--force` doesn't override, or at directories other than the ones confirmed."""

from lemonaid.config import Config, PlaceRoot
from lemonaid.places import ownership, self_install, target, teardown, toss_forced, toss_preview


def _doomed(tmp_path) -> target.TossTarget:
    (tmp_path / "feat").mkdir()
    place = ownership.Place(
        "feat", PlaceRoot(path=tmp_path, destroy="release {key}"), tmp_path / "feat"
    )
    pane = ownership.Pane("work", "@1", "%1", None)
    return target.TossTarget("work", [place], place, {"@1": [pane]}, {}, [])


def _setup(monkeypatch, doomed, editable: str = "") -> list:
    monkeypatch.setattr(target, "resolve_toss_target", lambda *_a, **_kw: (doomed, "no such place"))
    monkeypatch.setattr(self_install, "editable_install_refusal", lambda _doomed: editable)
    monkeypatch.setattr(teardown, "concerns", lambda _place: ["2 commits not in origin/main"])
    monkeypatch.setattr(toss_preview.escape, "preview", lambda _session: ([], ""))
    monkeypatch.setattr(toss_preview.toss_warning, "affected", lambda _doomed: [])
    tossed: list = []
    monkeypatch.setattr(teardown, "toss", lambda *a, **_kw: tossed.append(a[0]) or None)
    return tossed


def _now(monkeypatch, doomed) -> None:
    monkeypatch.setattr(target, "resolve_toss_target", lambda *_a, **_kw: (doomed, ""))


def test_the_preview_shows_what_a_plain_toss_refuses_and_the_toss_goes_ahead(monkeypatch, tmp_path):
    tossed = _setup(monkeypatch, _doomed(tmp_path))

    confirmed = toss_forced.preview(Config(), "work")
    shown = confirmed.shown

    assert (shown["refusal"], shown["released"], shown["session"]) == ("", ["feat"], "work")
    assert shown["reasons"] == [f"feat ({tmp_path}): 2 commits not in origin/main"]
    assert toss_forced.toss(Config(), confirmed) == ""
    assert tossed == ["work"]


def test_a_new_window_or_new_unfinished_work_is_not_tossed(monkeypatch, tmp_path):
    doomed = _doomed(tmp_path)
    tossed = _setup(monkeypatch, doomed)
    confirmed = toss_forced.preview(Config(), "work")
    windows = {**doomed.session_windows, "@2": [ownership.Pane("work", "@2", "%2", None)]}
    _now(monkeypatch, doomed._replace(session_windows=windows))

    new_window = toss_forced.toss(Config(), confirmed)
    _now(monkeypatch, doomed)
    monkeypatch.setattr(teardown, "concerns", lambda _place: ["3 dirty"])
    dirtier = toss_forced.toss(Config(), confirmed)

    assert "windows @2 appeared" in new_window
    assert dirtier == "There is more to lose than you confirmed (3 dirty); nothing was closed."
    assert not tossed


def test_a_pane_split_into_a_confirmed_window_is_not_tossed(monkeypatch, tmp_path):
    doomed = _doomed(tmp_path)
    tossed = _setup(monkeypatch, doomed)
    confirmed = toss_forced.preview(Config(), "work")
    split = [*doomed.session_windows["@1"], ownership.Pane("work", "@1", "%2", None)]
    _now(monkeypatch, doomed._replace(session_windows={"@1": split}))

    assert "a pane moved or was added" in toss_forced.toss(Config(), confirmed)
    assert not tossed


def test_a_window_closed_since_the_confirm_still_tosses(monkeypatch, tmp_path):
    doomed = _doomed(tmp_path)
    windows = {**doomed.session_windows, "@0": [ownership.Pane("work", "@0", "%0", None)]}
    tossed = _setup(monkeypatch, doomed._replace(session_windows=windows))
    confirmed = toss_forced.preview(Config(), "work")
    _now(monkeypatch, doomed)

    assert toss_forced.toss(Config(), confirmed) == ""
    assert tossed == ["work"]


def test_other_directories_than_the_confirmed_ones_are_not_tossed(monkeypatch, tmp_path):
    doomed = _doomed(tmp_path)
    tossed = _setup(monkeypatch, doomed)
    confirmed = toss_forced.preview(Config(), "work")
    _now(monkeypatch, doomed._replace(places=[doomed.place._replace(directory=tmp_path / "x")]))

    assert "nothing was closed" in toss_forced.toss(Config(), confirmed)
    assert not tossed


def test_the_running_lemonaid_checkout_still_refuses(monkeypatch, tmp_path):
    tossed = _setup(monkeypatch, _doomed(tmp_path), editable="it holds the running lemonaid")

    confirmed = toss_forced.preview(Config(), "work")

    assert confirmed.shown["refusal"] == "it holds the running lemonaid"
    assert toss_forced.toss(Config(), confirmed) == "it holds the running lemonaid"
    assert not tossed


def test_a_place_that_is_gone_is_reported(monkeypatch):
    tossed = _setup(monkeypatch, None)

    confirmed = toss_forced.preview(Config(), "work")

    assert confirmed.shown["refusal"] == "no such place"
    assert toss_forced.toss(Config(), confirmed) == "no such place"
    assert not tossed


def test_work_that_changes_after_the_shown_inspection_is_not_tossed(monkeypatch, tmp_path):
    tossed = _setup(monkeypatch, _doomed(tmp_path))
    inspections = iter([[], ["1 uncommitted"]])
    monkeypatch.setattr(teardown, "concerns", lambda _place: next(inspections))

    confirmed = toss_forced.preview(Config(), "work")
    said = toss_forced.toss(Config(), confirmed)

    assert confirmed.shown["reasons"] == []
    assert said == "There is more to lose than you confirmed (1 uncommitted); nothing was closed."
    assert not tossed
