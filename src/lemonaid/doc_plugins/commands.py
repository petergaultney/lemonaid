"""`lemonaid <plugin> ...`: a document plugin's own commands, such as replying to a comment.

lemonaid runs the plugin's command with the words after its name, and with `LEMONAID` set
to the command that runs this lemonaid, for the host commands a plugin calls back.
"""

import argparse
import os
import shlex
import sys
from collections import abc

from ..plugins.command import Plugin
from . import configured


def _exec(plugin: Plugin, args: abc.Sequence[str]) -> None:
    argv = [*plugin.argv, *(args or ["--help"])]
    lemonaid = shlex.join([sys.executable, "-m", "lemonaid"])
    try:
        os.execvpe(argv[0], argv, {**os.environ, "LEMONAID": lemonaid})
    except OSError as error:
        sys.exit(f"cannot run the {plugin.name} plugin ({argv[0]}): {error}")


def add(subparsers: argparse._SubParsersAction) -> None:
    """A command for each plugin not named like one of lemonaid's own commands."""
    for plugin in configured.plugins():
        if plugin.name in subparsers.choices:
            continue

        ap = subparsers.add_parser(
            plugin.name,
            help=f"The {plugin.name} document plugin's own commands",
            add_help=False,
            prefix_chars="\0",  # so every word, `--help` too, goes to the plugin
        )
        ap.add_argument("args", nargs=argparse.REMAINDER)
        ap.set_defaults(func=lambda a, p=plugin: _exec(p, a.args))
