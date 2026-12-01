"""`lemonaid relay-comments reply|comment`: write a comment signed as the lemon running it.

lemonaid runs this executable for `lemonaid relay-comments <args>`, with `LEMONAID` set to the
command that reaches it back. The comment's text is read from stdin.
"""

import argparse
import sys
from collections import abc
from pathlib import Path

from . import writing


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="lemonaid relay-comments",
        description="Write a Relay comment signed with your own Brief-ID; the text is stdin.",
    )
    sub = ap.add_subparsers(dest="command", required=True)
    reply = sub.add_parser("reply", help="Answer a thread, by the key its wake shows")
    reply.add_argument("doc", type=Path)
    reply.add_argument("key")
    comment = sub.add_parser("comment", help="Start a thread on text in the document")
    comment.add_argument("doc", type=Path)
    comment.add_argument("--on", required=True, help="text that occurs once, to highlight")
    for p in (reply, comment):
        p.add_argument("--role", default="", help="Author, Reviewer, Parent or Lead")
    return ap


def run(argv: abc.Sequence[str]) -> int:
    a = _parser().parse_args(argv)
    doc = a.doc.expanduser().resolve()
    try:
        author, author_id = writing.signer(doc, a.role)
        block = writing.block(author, author_id, sys.stdin.read())
        if a.command == "reply":
            writing.reply(doc, a.key, block)
        else:
            writing.comment(doc, a.on, block)
    except (writing.Refused, OSError) as error:
        print(f"not written: {error}", file=sys.stderr)
        return 1

    print(f"written as {author} ({author_id})")
    return 0
