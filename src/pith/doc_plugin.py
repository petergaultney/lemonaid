"""`pith doc-plugin`: pith's comments, as a lemonaid document plugin (lemonaid's
docs/doc-plugins.md). lemonaid starts it once and sends it one request at a time on stdin:
`threads` lists the comments in a Python or Markdown file's threads section that wait on the
reader, and `body` gives the text without pith's markers and section, so adding or stripping
comments never reads as an edit. Listed before `relay-comments`, so Relay reads what it leaves.
"""

import datetime as dt
import hashlib
import json
import pathlib
import shlex
import sys
import typing as ty
from collections import abc

from . import signature
from .comments import edits, model, parse, threads

_HELLO: ty.Final = b"lemonaid-doc-plugin 1\n"
_COMMENT_LIMIT: ty.Final = 4000
_GIST_LENGTH: ty.Final = 100


def answer(operation: str, path: str, text: str, names: abc.Set[str]) -> str:
    # the target's kind, as `pith comments` decides it: a link `notes.md` to `code.py` is Python
    kind = model.file_kind(str(pathlib.Path(path).resolve()))
    if operation == "body":
        return body(text, kind)
    return "".join(f"{line}\n" for line in _yield_thread_lines(path, text, kind, names))


def body(text: str, kind: model.FileKind | None) -> str:
    """The text without pith's comments. Unlike `strip`, this removes every marker a root
    comment owns even when there are two or they are reversed: the body is only compared,
    never written back."""
    parsed = parse.parse(text, kind) if kind is not None else None
    if parsed is None or (parsed.section is None and not parsed.markers):
        return text
    root_ids = {c.id for c in parsed.comments if c.re is None}
    removed = [model.Edit(*m.carrier, "") for m in parsed.markers if m.id in root_ids]
    if parsed.section is not None:
        removed.append(model.Edit(parsed.section.start, parsed.section.end, ""))
    return edits.apply(text, removed)


def _yield_thread_lines(
    path: str, text: str, kind: model.FileKind | None, names: abc.Set[str]
) -> abc.Iterator[str]:
    """One record per thread: keyed by its first comment and a digest of all of it, so any
    change to the thread changes the key; the author who wrote last; and, when comments in
    it wait on the reader, those comments, each with its id."""
    parsed = parse.parse(text, kind) if kind is not None else None
    if parsed is None or parsed.section is None:
        return
    if any(e.kind in ("section", "record") for e in parsed.errors):
        yield "incomplete"  # a comment missing from this reading may only be unreadable
    waiting_ids = {c.id for c in threads.unanswered(parsed, signature.forms(names))}
    if waiting_ids:
        in_order = [c.id for c in parsed.comments if c.id in waiting_ids]
        yield f"note {_how_to_answer(path, in_order)}"
    for thread in threads.threads(parsed):
        nodes = _nodes(thread.root)
        latest = max((n.comment for n in nodes), key=_written_order)
        waiting = [n.comment for n in nodes if n.comment.id in waiting_ids]
        yield f"thread {thread.root.comment.id}:{_digest(nodes)}"
        yield f"last {_one_line(latest.author)}"
        if waiting:
            yield "waiting"
        yield f"gist {_gist(waiting[-1] if waiting else latest)}"
        shown = "\n\n".join(_text(c) for c in (waiting or [latest]))
        yield from (f"text {line}" for line in shown.split("\n"))


def _nodes(root: model.Node) -> list[model.Node]:
    """The thread's nodes in tree order, walked with a stack: a chain of replies can be
    deeper than Python's recursion limit."""
    found, stack = [], [root]
    while stack:
        node = stack.pop()
        found.append(node)
        stack.extend(reversed(node.replies))
    return found


def _digest(nodes: list[model.Node]) -> str:
    said = [
        [n.comment.id, n.comment.re, n.comment.author, n.comment.at, n.comment.body,
         list(n.comment.span or ()), n.comment.by_lemon, n.resolved]
        for n in nodes
    ]  # fmt: skip
    return hashlib.sha1(json.dumps(said).encode()).hexdigest()[:12]


def _written_order(comment: model.Comment) -> tuple[dt.datetime, int]:
    return model.instant(comment.at) or dt.datetime.min.replace(tzinfo=dt.UTC), comment.offset


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _text(comment: model.Comment) -> str:
    about = f"re {comment.re}" if comment.re else "new thread"
    said = comment.body.strip()
    if len(said) > _COMMENT_LIMIT:
        omitted = len(said) - _COMMENT_LIMIT
        said = (
            f"{said[:_COMMENT_LIMIT]}... ({omitted} characters omitted; read the file for the rest)"
        )
    return f"{_one_line(comment.author)} [{comment.id}, {about}]:\n{said}"


def _gist(comment: model.Comment) -> str:
    return f"{_one_line(comment.author)} [{comment.id}]: {_one_line(comment.body)}"[:_GIST_LENGTH]


def _how_to_answer(path: str, ids: list[str]) -> str:
    quoted = shlex.quote(path)
    return (
        f"Ids: {', '.join(ids)}. Read them with their code: pith comments list {quoted}"
        f" --unanswered --self. Answer each with pith comments reply {quoted} --re <id>"
        " --self <body>. If someone replied first, the reply is refused and shows what they"
        " wrote: add only what they didn't say, with the --after it names, or nothing."
    )


def _request(stdin: ty.BinaryIO) -> tuple[str, str, str, set[str]] | None:
    """(operation, path, text, names) of the next request, or None once stdin closes, even
    partway through a request."""
    first = stdin.readline()
    if not first.endswith(b"\n"):
        return None
    operation, _, path = first.decode().rstrip("\n").partition(" ")
    names: set[str] = set()
    while (line := stdin.readline().decode()).startswith("name "):
        names.add(line[len("name ") :].rstrip("\n"))
    size = line.removeprefix("text ").strip()
    if not line.startswith("text ") or not size.isdigit():
        return None
    text = stdin.read(int(size))
    return (operation, path, text.decode(), names) if len(text) == int(size) else None


def serve(stdin: ty.BinaryIO, stdout: ty.BinaryIO) -> None:
    stdout.write(_HELLO)
    stdout.flush()
    while (request := _request(stdin)) is not None:
        operation, path, text, names = request
        if operation not in ("body", "threads"):
            stdout.write(f"error unknown operation {operation}\n".encode())
        else:
            try:
                result = answer(operation, path, text, names).encode()
            except Exception as error:  # one bad document must not end the plugin
                stdout.write(f"error {_one_line(str(error)) or type(error).__name__}\n".encode())
            else:
                stdout.write(f"ok {len(result)}\n".encode() + result)
        stdout.flush()


def main() -> int:
    serve(sys.stdin.buffer, sys.stdout.buffer)
    return 0
