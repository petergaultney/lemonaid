"""`pith lsp`, which an editor starts, and `pith editor`, through which a lemon reaches
the editor that started it.

    pith lsp
    pith editor open <path> [--line <n>] [--lemon <channel>] [--focus]
    pith editor notify <message>
    pith editor nvim-path
    pith editor emacs-path
"""

import argparse
import functools
import os
import pathlib
import shlex
import shutil
import sys
import typing as ty

from .. import host, location
from ..comments import listing, model, notice
from . import registry

_PROBE_SECONDS: ty.Final = 0.5
# The nvim client: a plugin directory to put on nvim's 'runtimepath' (see `nvim/lua/pith`).
_NVIM_CLIENT: ty.Final = pathlib.Path(__file__).parent / "nvim"
# The emacs client: a directory to put on emacs's `load-path` (see `emacs/pith.el`).
_EMACS_CLIENT: ty.Final = pathlib.Path(__file__).parent / "emacs"
# The editors with a pith client, by the program `$EDITOR` names.
_EDITORS_WITH_A_CLIENT: ty.Final = frozenset({"nvim", "emacs", "emacsclient"})
_INSTALL_HINT: ty.Final = (
    "`pith lsp` needs the `lsp` extra: install `lemonaid-inbox[lsp]`, which ships pith"
    " (for an editable install, `uv tool install -e '.[lsp]'`)"
)


class _NoEditor(Exception):
    pass


class _Unreachable(_NoEditor):
    """No editor asked answered at all, as against one that answered with a refusal."""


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

    # The reply the file is about, the latest unread one (from the named lemon, if one is),
    # after dismissals, so the lemon chosen and the reply opened at belong together.
    latest = notice.latest_reply(target, a.lemon)

    @functools.cache
    def lemon() -> str:
        replier = latest.lemon if latest else ""
        return a.lemon or replier or host.own_channel()

    # Named a lemon (as a reply row's Enter does), the file opens beside that lemon: in the
    # editor in its terminal workspace, else a new one there. An editor elsewhere whose
    # workspace holds the file would be in some other workspace, often not the one you mean.
    # With no lemon named: the editor whose workspace holds the file, then the one beside the
    # lemon the file is about, then the one in your own terminal workspace; failing all, a new
    # one beside the lemon. A tier whose editors don't answer passes to the next.
    tiers: list[ty.Callable[[], list[registry.Record]]] = (
        [lambda: _near(servers, host.lemon_location(a.lemon))]
        if a.lemon
        else [
            lambda: [record for record in servers if record.covers(target)],
            lambda: _near(servers, host.lemon_location(lemon()) if lemon() else None),
            lambda: _near(servers, location.here()),
        ]
    )
    # With no line asked for, it opens at that reply, which an editor finds in its buffer,
    # where an unsaved reply is too.
    reply = latest.comment if latest and a.line is None else None
    message = {
        "op": "show",
        "path": str(target),
        "line": a.line,
        "reply": reply,
        "focus": a.focus,
    }
    unreachable: list[str] = []
    for tier in tiers:
        candidates = tier()
        if not candidates:
            continue
        try:
            server, answer = _ask(candidates, message)
        except _Unreachable as error:
            unreachable.append(str(error))
            continue
        if not answer.get("shown"):
            raise _NoEditor(f"the editor didn't open {a.path}")
        if a.focus and server.location.pane:  # and take you there
            try:
                host.bring_forward(server.location)
            except host.Unavailable as error:
                print(f"pith editor: not brought forward: {error}", file=sys.stderr)
        return
    line = a.line or (_line_on_disk(target, reply) if reply else None)
    _open_beside(lemon(), target, line, a.focus, unreachable)


def _line_on_disk(target: pathlib.Path, reply: str) -> int | None:
    """The line of the anchor whose thread holds *reply* in the file as saved: for a new
    editor, which has no buffer of it yet."""
    kind = model.file_kind(str(target))
    if kind is None:
        return None
    try:
        with open(target, encoding="utf-8", newline="") as file:  # offsets need its line endings
            text = file.read()
    except (OSError, UnicodeDecodeError):
        return None
    return listing.reply_line(text, kind, reply)


def _near(servers: list[registry.Record], where: location.Location | None) -> list[registry.Record]:
    return [record for record in servers if where and location.near(record.location, where)]


def _open_beside(
    lemon: str, target: pathlib.Path, line: int | None, focus: bool, unreachable: list[str]
) -> None:
    if not lemon:
        raise _NoEditor(
            "; ".join(unreachable)
            if unreachable
            else f"no editor server has a workspace that holds {target}, none runs in your"
            " terminal workspace, and no lemon wrote in it to open an editor beside"
        )
    command = _editor_argv(target, line)
    # By its full path: a pane that can't find the program would close at once, and lemonaid
    # would already have said it opened, so a missing editor must fail here, where the inbox
    # can still fall back to the row's URI.
    program = shutil.which(command[0])
    if program is None:
        raise _NoEditor(f"{command[0]} isn't on PATH, so no editor can open beside {lemon}")
    if pathlib.Path(program).name not in _EDITORS_WITH_A_CLIENT:
        print(
            f"pith editor: $EDITOR is {command[0]}; only nvim and emacs have a pith client, so"
            " the file opens without its comments",
            file=sys.stderr,
        )
    # absolute, since the new window runs it in the lemon's directory, not ours
    command = [str(pathlib.Path(program).absolute()), *command[1:]]
    try:
        host.open_beside(lemon, command, focus)
    except host.Unavailable as error:
        raise _NoEditor(f"couldn't open an editor beside {lemon}: {error}") from error


def _editor_argv(target: pathlib.Path, line: int | None) -> list[str]:
    """`$EDITOR` (else nvim) on *target*, at *line* in the `+<line>` form vi and emacs take."""
    command = shlex.split(os.environ.get("EDITOR") or "") or ["nvim"]
    return [*command, *([f"+{line}"] if line else []), str(target)]


def _notify(a: argparse.Namespace) -> None:
    servers = registry.live()
    if not servers:
        raise _NoEditor("no editor server is running")
    _ask(servers, {"op": "message", "text": a.message})  # shown wherever that editor is


def _nvim_path(_: argparse.Namespace) -> None:
    print(_NVIM_CLIENT)


def _emacs_path(_: argparse.Namespace) -> None:
    print(_EMACS_CLIENT)


def _ask(
    servers: list[registry.Record], message: dict[str, ty.Any]
) -> tuple[registry.Record, dict[str, ty.Any]]:
    """Ask the server in the caller's terminal workspace, else the newest, passing over any
    that doesn't answer. To show a file, one that already has it open comes first, then one
    whose workspace holds it."""
    unreachable = []
    ordered = registry.by_preference(servers, location.here())
    if message["op"] == "show" and len(ordered) > 1:
        path = pathlib.Path(message["path"])
        ordered = sorted(ordered, key=lambda r: not r.covers(path))
        # The first that says it has the file open goes first, and we stop asking there; one
        # that didn't answer goes last, behind every one that did.
        answered, silent = [], []
        for record in ordered:
            has_it = _has_open(record, path)
            if has_it:
                rest = ordered[ordered.index(record) + 1 :]
                ordered = [record, *answered, *rest, *silent]
                break
            (answered if has_it is False else silent).append(record)
        else:
            ordered = [*answered, *silent]
    for server in ordered:
        try:
            answer = registry.request(server, message)
        except registry.Unreachable as error:
            unreachable.append(str(error))
            continue
        if "error" in answer:
            raise _NoEditor(answer["error"])
        return server, answer
    raise _Unreachable("; ".join(unreachable))


def _has_open(server: registry.Record, path: pathlib.Path) -> bool | None:
    """Whether *server* has *path* open, asked briefly; None when it didn't answer in time, so
    a stalled editor can't hold up one that answers."""
    try:
        answer = registry.request(
            server, {"op": "buffer", "path": str(path)}, timeout=_PROBE_SECONDS
        )
    except registry.Unreachable:
        return None
    return bool(answer.get("open"))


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
        help="open a file in an editor. With --lemon, in the editor in that lemon's terminal"
        " workspace (tmux session, WezTerm workspace), else in a new one beside it ($EDITOR,"
        " else nvim). Without it, in the editor whose workspace holds the file, else the one"
        " beside the lemon whose reply in it you haven't read, else the one in your terminal"
        " workspace, else in a new one beside that lemon",
    )
    opening.add_argument("path", type=pathlib.Path)
    opening.add_argument("--line", type=int, help="the line to show, from 1")
    opening.add_argument(
        "--lemon",
        default="",
        help="the lemon (its channel) the file is about, as an inbox opener's {under} gives it."
        " Naming one opens the file only beside it: in the editor in its terminal workspace,"
        " else a new one there, never an editor elsewhere. Without it, or empty, the lemon is"
        " the one whose reply in the file you haven't read, else the caller",
    )
    opening.add_argument(
        "--focus",
        action="store_true",
        help="move the cursor there, and switch your terminal to the editor's tmux window or"
        " WezTerm pane, on your own tmux server or WezTerm instance; by default the cursor"
        " stays put",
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

    emacs_path = sub.add_parser(
        "emacs-path",
        help="print the emacs client's directory, to add to emacs's `load-path`",
    )
    emacs_path.set_defaults(editor_func=_emacs_path)

    editor.set_defaults(func=_run_editor)
