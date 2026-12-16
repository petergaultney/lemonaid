"""The page a command names: its lemon, by the options every lemon command takes, and its name."""

import argparse
from pathlib import Path

from ..brief import command
from . import store


def brief(args: argparse.Namespace) -> tuple[Path | None, str]:
    """The brief of the lemon *args* names, or why there is none: a page belongs to its brief."""
    return command.own_brief(args)


def owner(args: argparse.Namespace) -> tuple[str, str]:
    path, problem = brief(args)
    return (path.stem, "") if path else ("", problem)


def page(args: argparse.Namespace) -> tuple[store.Page | None, str]:
    stem, problem = owner(args)
    found = next((p for p in store.of(stem) if p.name == args.name), None) if stem else None
    return found, problem or ("" if found else f"No page named {args.name!r}")
