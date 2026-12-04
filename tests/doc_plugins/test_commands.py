"""`lemonaid <plugin> ...` runs a document plugin's own commands."""

import argparse
import subprocess
import sys

from lemonaid.doc_plugins import commands, configured
from lemonaid.plugins import command

from .shared import RELAY

_ECHO = command.Plugin(
    "echoer", (sys.executable, "-c", "import os, sys; print(sys.argv[1:], os.environ['LEMONAID'])")
)


def _parser(monkeypatch, *plugins: command.Plugin) -> argparse.ArgumentParser:
    monkeypatch.setattr(configured, "plugins", lambda: plugins)
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers()
    subparsers.add_parser("watch")
    commands.add(subparsers)
    return parser


def test_a_plugin_gets_every_word_after_its_name_and_the_host_command(monkeypatch):
    ran = []
    monkeypatch.setattr(commands.os, "execvpe", lambda path, argv, env: ran.append((argv, env)))

    args = _parser(monkeypatch, _ECHO).parse_args(["echoer", "reply", "--role", "Lead"])
    args.func(args)

    ((argv, env),) = ran
    assert argv == [*_ECHO.argv, "reply", "--role", "Lead"]
    assert env["LEMONAID"].endswith("-m lemonaid")


def test_a_plugin_named_like_a_lemonaid_command_gets_none(monkeypatch):
    parser = _parser(monkeypatch, command.Plugin("watch", ("true",)), RELAY)

    assert parser.parse_args(["relay-comments", "reply"]).args == ["reply"]
    assert not hasattr(parser.parse_args(["watch"]), "args")


def test_relay_comments_help_goes_to_the_plugin():
    done = subprocess.run(
        [sys.executable, "-m", "lemonaid", "relay-comments", "--help"],
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert "Brief-ID" in done.stdout
