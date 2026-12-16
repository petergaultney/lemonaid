"""Which front end a recorded lemon, or the caller, runs in, with how to start lemons there."""

import argparse

from ..config import Config
from ..launch import openclaw_session, where, window
from ..messages import (
    autoresume_cmux,
    autoresume_tmux,
    autoresume_wezterm,
    draft_tmux,
    interrupt_tmux,
    press_tmux,
)
from . import interface, openclaw_chat, terminals, wezterm
from .tmux import adapter
from .wezterm import beside as wezterm_beside


def _beside_tmux(args: argparse.Namespace, config: Config) -> tuple[dict, str]:
    return where.in_new_window(args, config, window.own_session())


def _beside_wezterm(args: argparse.Namespace, config: Config) -> tuple[dict, str]:
    return where.in_new_tab(args, config, *wezterm.spawn.own_pane())


def _front_end(terminal: interface.Terminal) -> interface.FrontEnd | None:
    match terminal.name:
        case "tmux":
            return interface.FrontEnd(
                terminal,
                _beside_tmux,
                autoresume_tmux.start,
                autoresume_tmux.prompt,
                draft=draft_tmux.shown,
                clear_draft=draft_tmux.clear,
                restore=adapter.restorer,
                relocation=adapter.relocation(),
                popup=adapter.popup,
                rename_workspace=adapter.rename_session,
                interrupt=interrupt_tmux.interrupt,
                run_beside=adapter.run_beside,
                focus=adapter.focus,
                screen=autoresume_tmux.screen,
                press=press_tmux.press,
            )
        case "wezterm":
            return interface.FrontEnd(
                terminal,
                _beside_wezterm,
                autoresume_wezterm.start,
                autoresume_wezterm.prompt,
                run_beside=wezterm_beside.run_beside,
                focus=wezterm_beside.focus,
            )
        case "cmux":  # cmux can't type into a surface, so an idle lemon there can't be prompted
            return interface.FrontEnd(
                terminal, where.in_new_cmux_workspace, autoresume_cmux.start, None
            )
        case openclaw_chat.NAME:  # the gateway runs its turns, so lemonaid never resumes one
            return interface.FrontEnd(
                terminal,
                lambda args, config: openclaw_session.beside(args),
                None,
                openclaw_chat.prompt,
                typed=openclaw_chat.typed,
                reach=openclaw_chat.reach,
                previews=False,
                interrupt=openclaw_chat.interrupt,
            )
        case _:
            return None


def named(name: str | None) -> interface.FrontEnd | None:
    """The front end an inbox row's `switch_source` names, or None for one lemonaid doesn't know."""
    terminal = terminals.named(name)
    return _front_end(terminal) if terminal else None


def around_caller() -> interface.FrontEnd | None:
    here = next((each for each in terminals.all_terminals() if each.here()), None)
    return _front_end(here) if here else None
