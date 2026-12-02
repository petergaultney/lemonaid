"""`lemonaid page`: publish, list, read back and open a lemon's pages."""

import argparse
import json
import os
import sys
import webbrowser
from pathlib import Path

from ..brief import command
from ..config import load_config
from . import state, store, where


def _owner(args: argparse.Namespace) -> tuple[str, str]:
    """(brief stem, problem) of the lemon *args* names: a page belongs to its brief."""
    path, problem = command.own_brief(args)
    return (path.stem, "") if path else ("", problem)


def _page(args: argparse.Namespace) -> tuple[store.Page | None, str]:
    owner, problem = _owner(args)
    found = next((p for p in store.of(owner) if p.name == args.name), None) if owner else None
    return found, problem or ("" if found else f"No page named {args.name!r}")


def _as_json(page: store.Page) -> dict:
    return {
        "owner": page.owner,
        "name": page.name,
        "title": page.title,
        "path": str(page.path),
        "token": state.token(page.owner, page.name),
    }


def _cmd_add(args: argparse.Namespace) -> None:
    owner, problem = _owner(args)
    page = None
    if not problem:
        page, problem = store.add(owner, args.name, args.source.expanduser())
    url = where.stand()
    shown = (
        "\n".join(filter(None, (str(page.path), url and where.alone(url, page)))) if page else ""
    )
    command.finish(args, {"page": _as_json(page) if page else None}, problem, shown)


def _cmd_rm(args: argparse.Namespace) -> None:
    owner, problem = _owner(args)
    if not problem and not store.remove(owner, args.name):
        problem = f"No page named {args.name!r}"
    command.finish(args, {"removed": not problem}, problem, "" if problem else "removed")


def _cmd_list(args: argparse.Namespace) -> None:
    targeted = args.use_self or args.session or args.channel or args.id
    owner, problem = _owner(args) if targeted else ("", "")
    found = store.of(owner) if targeted and not problem else []
    found = found if targeted else list(store.everyone())
    lines = "\n".join(
        f"{p.name}\t{p.title}" if targeted else f"{p.owner}\t{p.name}\t{p.title}" for p in found
    )
    result = {"pages": [_as_json(p) for p in found], "cdns": list(load_config().web.page_cdns)}
    command.finish(args, result, problem, lines)


def _cmd_state(args: argparse.Namespace) -> None:
    page, problem = _page(args)
    saved: object = None
    if page and args.key:
        try:
            saved = state.load(page, args.key)
        except KeyError:
            problem = f"Page {args.name!r} has saved nothing under {args.key!r}"
    elif page:
        saved = state.everything(page)
    shown = "" if problem else json.dumps(saved, indent=2, ensure_ascii=False)
    command.finish(args, {"saved": saved}, problem, shown)


def _has_display() -> bool:
    return sys.platform == "darwin" or bool(
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    )


def _cmd_open(args: argparse.Namespace) -> None:
    page, problem = _page(args)
    if page is None:
        command.finish(args, {}, problem)
        return

    found = where.link(page)
    opened = not args.print and _has_display() and webbrowser.open(found)
    command.finish(args, {"url": found, "opened": opened}, "", "" if opened else found)


def _parser(verbs: argparse._SubParsersAction, name: str, summary: str) -> argparse.ArgumentParser:
    return command.parser(verbs, name, summary, target_required=name != "list")


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "page",
        help="A lemon's pages: web apps, such as charts, tools and forms, shown where its brief is",
        description="Publish, list, read back and open a lemon's pages. See docs/pages.md.",
    )
    verbs = parser.add_subparsers(dest="page_command", required=True)
    add = _parser(verbs, "add", "Copy a file or folder in as a page, replacing one of that name")
    add.add_argument("name", help="lowercase letters, digits and -")
    add.add_argument("source", type=Path, help="an HTML file, or a folder with an index.html")
    add.set_defaults(func=_cmd_add)
    rm = _parser(verbs, "rm", "Remove a page and what it saved")
    rm.add_argument("name")
    rm.set_defaults(func=_cmd_rm)
    listed = _parser(verbs, "list", "A lemon's pages, or every lemon's without a target")
    listed.set_defaults(func=_cmd_list)
    saved = _parser(verbs, "state", "What a page saved, as JSON: one key, or all of them")
    saved.add_argument("name")
    saved.add_argument("key", nargs="?", default="")
    saved.set_defaults(func=_cmd_state)
    opened = _parser(verbs, "open", "Open a page in the browser: the stand's link, or the file")
    opened.add_argument("name")
    opened.add_argument("--print", action="store_true", help="print where, don't open it")
    opened.set_defaults(func=_cmd_open)
