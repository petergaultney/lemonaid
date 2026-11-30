"""`pith lsp`, which an editor starts, and `pith editor`, through which a lemon reaches
the editor that started it.

    pith lsp
    pith editor open <path> [--line <n>] [--focus]
    pith editor notify <message>
    pith editor nvim-path
"""

import argparse
import pathlib
import sys
import typing as ty

from .. import location
from . import registry

# The nvim client: a plugin directory to put on nvim's 'runtimepath' (see `nvim/lua/pith`).
_NVIM_CLIENT: ty.Final = pathlib.Path(__file__).parent / "nvim"
_INSTALL_HINT: ty.Final = (
    "`pith lsp` needs the `lsp` extra: install `lemonaid-inbox[lsp]`, which ships pith"
    " (for an editable install, `uv tool install -e '.[lsp]'`)"
)


class _NoEditor(Exception):
    pass


def _lsp(_: argparse.Namespace) -> None:
    try:
        from . import server
    except ImportError:
        print(_INSTALL_HINT, file=sys.stderr)
        sys.exit(2)
    server.main()


def _open(a: argparse.Namespace) -> None:
    target = a.path.resolve()
    if a.line is not None and a.line < 1:
        raise _NoEditor("--line counts from 1")
    servers = registry.live()
    caller = location.here()
    # A review guide or a note lives outside every repo an editor has open, and the
    # editor in your own terminal workspace is the one you are looking at.
    candidates = [record for record in servers if record.covers(target)] or [
        record for record in servers if location.near(record.location, caller)
    ]
    if not candidates:
        raise _NoEditor(
            f"no editor server has a workspace that holds {a.path}, and none runs in your"
            " terminal workspace"
        )
    server, answer = _ask(
        candidates, {"op": "show", "path": str(target), "line": a.line, "focus": a.focus}
    )
    if not answer.get("shown"):
        raise _NoEditor(f"the editor didn't open {a.path}")
    if a.focus:  # and take you there: the editor's tmux window or WezTerm pane
        location.bring_forward(server.location, location.here())


def _notify(a: argparse.Namespace) -> None:
    servers = registry.live()
    if not servers:
        raise _NoEditor("no editor server is running")
    _ask(servers, {"op": "message", "text": a.message})  # shown wherever that editor is


def _nvim_path(_: argparse.Namespace) -> None:
    print(_NVIM_CLIENT)


def _ask(
    servers: list[registry.Record], message: dict[str, ty.Any]
) -> tuple[registry.Record, dict[str, ty.Any]]:
    """Ask the server in the caller's terminal workspace, else the newest, passing over any
    that doesn't answer."""
    unreachable = []
    for server in registry.by_preference(servers, location.here()):
        try:
            answer = registry.request(server, message)
        except registry.Unreachable as error:
            unreachable.append(str(error))
            continue
        if "error" in answer:
            raise _NoEditor(answer["error"])
        return server, answer
    raise _NoEditor("; ".join(unreachable))


def _run_editor(a: argparse.Namespace) -> ty.NoReturn:
    try:
        a.editor_func(a)
    except _NoEditor as error:
        print(f"pith editor: {error}", file=sys.stderr)
        sys.exit(1)
    sys.exit(0)


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    lsp = subparsers.add_parser(
        "lsp", help="the review-comments language server, which an editor starts over stdio"
    )
    lsp.set_defaults(func=_lsp)

    editor = subparsers.add_parser(
        "editor",
        help="open a file or show a message in the editor running `pith lsp`",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = editor.add_subparsers(dest="editor_command", required=True)

    opening = sub.add_parser(
        "open",
        help="open a file in the editor whose workspace holds it, else in the editor in your"
        " terminal workspace (tmux session, WezTerm workspace)",
    )
    opening.add_argument("path", type=pathlib.Path)
    opening.add_argument("--line", type=int, help="the line to show, from 1")
    opening.add_argument(
        "--focus",
        action="store_true",
        help="move the cursor there, and switch your terminal to the editor's tmux window or"
        " WezTerm pane; by default the cursor stays put",
    )
    opening.set_defaults(editor_func=_open)

    notify = sub.add_parser("notify", help="show a message in the editor")
    notify.add_argument("message")
    notify.set_defaults(editor_func=_notify)

    nvim_path = sub.add_parser(
        "nvim-path",
        help="print the nvim client's plugin directory, to add to nvim's 'runtimepath'",
    )
    nvim_path.set_defaults(editor_func=_nvim_path)

    editor.set_defaults(func=_run_editor)
