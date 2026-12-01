"""`lemonaid stand`, which `lemonaid grove` no longer serves."""

import argparse

import pytest

from lemonaid.grove import cli as grove_cli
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


def test_a_groves_color_is_served_as_six_hex_digits():
    assert cli._grove(_parsed("stand", "serve", "--color", "#FfF")).color == "#ffffff"
    assert cli._grove(_parsed("stand", "serve")).color == ""
    with pytest.raises(SystemExit):
        cli._grove(_parsed("stand", "serve", "--color", "blue"))
