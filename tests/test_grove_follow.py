import subprocess

from lemonaid import config
from lemonaid.front_end.tmux import grove_follow, popup_binding, scratch_geometry


def _config(monkeypatch, **settings):
    monkeypatch.setattr(
        grove_follow,
        "load_config",
        lambda: config.Config(tmux_session=config.TmuxSessionConfig(**settings)),
    )


def test_off_by_default():
    assert config.TmuxSessionConfig().grove_brings_follow_pane is False


def test_ensure_does_nothing_when_off(monkeypatch):
    _config(monkeypatch)
    monkeypatch.setattr(
        grove_follow.scratch, "ensure_scratch", lambda *a: (_ for _ in ()).throw(AssertionError)
    )

    grove_follow.ensure()


def test_ensure_shows_the_brief_after_opening_the_pane(monkeypatch):
    _config(monkeypatch, grove_brings_follow_pane=True, scratch_view="brief")
    monkeypatch.setattr(grove_follow.scratch, "current_position", lambda default: "left")
    monkeypatch.setattr(scratch_geometry.scratch, "saved_size", lambda position: "")
    monkeypatch.setattr(grove_follow.scratch, "ensure_scratch", lambda size, position: "created")
    shown = []
    monkeypatch.setattr(grove_follow.scratch_brief, "show_here", lambda: shown.append(1))

    grove_follow.ensure()

    assert shown == [1]


def test_ensure_leaves_a_pane_already_visible_alone(monkeypatch):
    _config(monkeypatch, grove_brings_follow_pane=True, scratch_view="brief")
    monkeypatch.setattr(grove_follow.scratch, "current_position", lambda default: "left")
    monkeypatch.setattr(scratch_geometry.scratch, "saved_size", lambda position: "")
    monkeypatch.setattr(
        grove_follow.scratch, "ensure_scratch", lambda size, position: "already_visible"
    )
    monkeypatch.setattr(
        grove_follow.scratch_brief, "show_here", lambda: (_ for _ in ()).throw(AssertionError)
    )

    grove_follow.ensure()


def test_ensure_over_starts_nothing_when_off(monkeypatch):
    _config(monkeypatch)
    monkeypatch.setattr(
        grove_follow.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(AssertionError)
    )

    grove_follow.ensure_over("/dev/ttys001")


def test_ensure_over_runs_in_the_clients_session_pane(monkeypatch):
    _config(monkeypatch, grove_brings_follow_pane=True)
    asked = []

    def run(args):
        asked.append(args)
        out = "/dev/ttys009\tuser\n" if args[0] == "list-clients" else "%7\n"
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")

    monkeypatch.setattr(grove_follow.command, "run", run)
    started = []
    monkeypatch.setattr(
        grove_follow.subprocess, "Popen", lambda cmd, **kw: started.append((cmd, kw["env"]))
    )

    grove_follow.ensure_over("/dev/ttys009")

    assert asked[1][:3] == ["display-message", "-t", "=user:"]
    assert started[0][0][-2:] == ["tmux", "grove-follow"]
    assert started[0][1]["TMUX_PANE"] == "%7"


def test_ensure_bootstraps_follow_from_config(monkeypatch):
    _config(monkeypatch, grove_brings_follow_pane=True, follow_scratch=True)
    monkeypatch.setattr(grove_follow.scratch, "current_position", lambda default: "left")
    monkeypatch.setattr(scratch_geometry.scratch, "saved_size", lambda position: "")
    monkeypatch.setattr(grove_follow.scratch, "ensure_scratch", lambda size, position: "shown")
    booted = []
    monkeypatch.setattr(grove_follow.scratch, "bootstrap_follow", booted.append)

    grove_follow.ensure()

    assert booted == [True]


def test_the_grove_binding_ensures_the_follow_pane_before_a_warm_popup():
    text = popup_binding.binding("grove", "G", 3, " grove ", follow=True)

    assert "run-shell -b 'lemonaid tmux grove-follow'" in text
    assert text.index("grove-follow") < text.index("display-popup")


def test_other_bindings_are_unchanged():
    assert "grove-follow" not in popup_binding.binding("other", "G", 3, " other ")
