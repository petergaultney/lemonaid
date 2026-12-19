"""`lemonaid-relay-comments`: the Relay Comments document plugin.

With no arguments it serves lemonaid's document plugin protocol on stdin and stdout until
stdin closes (docs/doc-plugins.md). With a command, such as `reply`, it writes a comment.
"""

import shlex
import sys
import typing as ty
from collections import abc

from . import attribution, commands, threads

_HELLO: ty.Final = b"lemonaid-doc-plugin 1\n"


def _comment_lines(thread: str, start: int) -> abc.Iterator[str]:
    if span := threads.highlighted(thread, start):
        yield f"span {span[0]} {span[1]}"
    for author, _, said in threads.blocks(thread):
        yield f"comment {' '.join(author.splitlines())}"
        yield from (
            f"body {line}"
            for line in threads.shorten(said.strip(), threads.COMMENT_LIMIT).split("\n")
        )


_NOTE: ty.Final = (
    "note Answer a thread only with the `reply:` command under it; it signs with your"
    " Brief-ID. Never write a comment block by hand, and never sign as anyone else."
)


def _thread_lines(path: str, text: str, mine: abc.Set[str]) -> abc.Iterator[str]:
    found = threads.passages(text)
    if found:
        yield _NOTE
    ids, authors = attribution.identities(text)
    starts = (start for _, start in threads.located(text))
    for (thread, passage), start in zip(found, starts, strict=True):
        author = threads.last_block(thread)[0]
        warnings = attribution.warnings(thread, ids, authors)
        yield f"thread {threads.key(thread)}"
        yield f"last {' '.join(author.splitlines())}"
        if not threads.is_mine(thread, mine):
            yield "waiting"
        yield f"gist {'(see warning) ' if warnings else ''}{threads.gist(thread)}"
        yield from (f"text {line}" for line in warnings)
        yield from (f"text {line}" for line in threads.full_text(thread, passage).split("\n"))
        yield f"text reply: lemonaid relay-comments reply {shlex.quote(path)} {threads.key(thread)}"
        yield from _comment_lines(thread, start)


def answer(operation: str, path: str, text: str, names: abc.Set[str]) -> str:
    if operation == "body":
        return threads.body_without_threads(text)

    return "".join(f"{line}\n" for line in _thread_lines(path, text, names))


def _request(stdin: ty.BinaryIO) -> tuple[str, str, str, set[str]] | None:
    """(operation, path, text, names) of the next request, or None once stdin closes, even
    partway through a request. Fields other than `name`, such as a `comment` request's, are
    read and dropped, so that request too gets its answer."""
    first = stdin.readline()
    if not first.endswith(b"\n"):
        return None

    operation, _, path = first.decode().rstrip("\n").partition(" ")
    names: set[str] = set()
    while (line := stdin.readline().decode()) and not line.startswith("text "):
        if line.startswith("name "):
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
            result = answer(operation, path, text, names).encode()
            stdout.write(f"ok {len(result)}\n".encode() + result)
        stdout.flush()


def main() -> int:
    if len(sys.argv) > 1:
        return commands.run(sys.argv[1:])

    serve(sys.stdin.buffer, sys.stdout.buffer)
    return 0
