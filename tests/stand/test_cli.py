"""`lemonaid stand`, which `lemonaid grove` no longer serves."""

import argparse

import pytest

from lemonaid import grove_name
from lemonaid.grove import cli as grove_cli
from lemonaid.inbox import db
from lemonaid.stand import cli


def _parsed(*words: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    grove_cli.setup_parser(subparsers)
    cli.setup_parser(subparsers)
    return parser.parse_args(words)


def test_stand_serves_pairs_and_lists_devices():
    assert _parsed("stand", "serve", "--lan").func is cli._cmd_serve
    assert _parsed("stand", "pair", "--lasts", "30").lasts == 30
    assert _parsed("stand", "devices").func.__name__ == "_cmd_devices"


def test_grove_no_longer_serves():
    with pytest.raises(SystemExit):
        _parsed("grove", "serve")


def test_a_groves_color_is_given_as_six_hex_digits():
    assert cli._given(_parsed("stand", "serve", "--color", "#FfF")).color == "#ffffff"
    assert cli._given(_parsed("stand", "serve")) == grove_name.UNNAMED
    with pytest.raises(SystemExit):
        cli._given(_parsed("stand", "serve", "--color", "blue"))


def test_the_flags_name_only_a_grove_that_has_no_name_or_color_yet(capsys):
    with db.connect() as conn:
        cli._name_once(conn, grove_name.GroveName("home-server", "#2e7d5b"))
        assert grove_name.read(conn) == grove_name.GroveName("home-server", "#2e7d5b")

        cli._name_once(conn, grove_name.GroveName("desk", ""))
        assert grove_name.read(conn).name == "home-server"
        assert "already named home-server" in capsys.readouterr().out


def test_a_second_server_can_leave_push_to_the_first():
    assert _parsed("stand", "serve", "--no-push").no_push
    assert "https://push.example/1" not in cli._pushable(True, True)()
    assert cli._pushable(False, False) is None


def test_the_home_network_is_served_only_over_https():
    with pytest.raises(SystemExit, match="--cert"):
        cli._cmd_serve(_parsed("stand", "serve", "--lan"))
