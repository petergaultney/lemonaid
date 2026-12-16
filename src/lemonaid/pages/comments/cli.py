"""`lemonaid page comments|reply|resolve|reopen`: a lemon's side of the comments on its pages."""

import argparse
import sys
from collections import abc

from ...brief import command, identity
from .. import named, store
from . import log, threads


def _when(at: str) -> str:
    return at[:16].replace("T", " ")


def _text(thread: threads.Thread) -> str:
    state = "resolved" if thread.resolved else "waiting on you" if thread.waiting else "answered"
    quote = "\n".join(f"  > {line}" for line in thread.quote.splitlines())
    said = "\n".join(
        f"  {c['author']}, {_when(c['at'])} UTC ({c['id']}):\n"
        + "\n".join(f"    {line}" for line in c["body"].splitlines())
        for c in thread.comments
    )
    where = f"on {thread.file}" + ("" if thread.quote else ", the whole page")
    return "\n".join(filter(None, (f"{thread.id} [{state}] {where}", quote, said)))


def _cmd_comments(args: argparse.Namespace) -> None:
    page, problem = named.page(args)
    found = threads.of(log.read(page)) if page else []
    if page and args.thread:
        root = log.roots(log.read(page)).get(args.thread, "")
        found = [t for t in found if t.id == root]
        problem = "" if found else f"No thread {args.thread!r} on this page"
    elif not args.all:
        found = [t for t in found if not t.resolved]
    result = {"threads": [{**t._asdict(), "waiting": t.waiting} for t in found]}
    command.finish(args, result, problem, "\n\n".join(map(_text, found)))


def _author(args: argparse.Namespace) -> str:
    path, _ = named.brief(args)
    return args.as_name or (path and identity.brief_name(identity.from_path(path))) or "Lemon"


def _cmd_reply(args: argparse.Namespace) -> None:
    page, problem = named.page(args)
    record = None
    if page:
        body = sys.stdin.read() if args.body == "-" else args.body
        record, _, problem = log.add(page, _author(args), body.strip(), args.thread, by="lemon")
    if page and record and args.resolve:
        problem = log.resolve(page, args.thread, _author(args), by="lemon")
    command.finish(args, {"comment": record}, problem, record["id"] if record else "")


def _changing(
    change: abc.Callable[[store.Page, argparse.Namespace], str], done: str
) -> abc.Callable[[argparse.Namespace], None]:
    def run(args: argparse.Namespace) -> None:
        page, problem = named.page(args)
        problem = change(page, args) if page else problem
        command.finish(args, {done: not problem}, problem, done)

    return run


def _resolve(page: store.Page, args: argparse.Namespace) -> str:
    return log.resolve(page, args.thread, _author(args), by="lemon")


def _reopen(page: store.Page, args: argparse.Namespace) -> str:
    return log.reopen(page, args.thread)


def add_verbs(verbs: argparse._SubParsersAction) -> None:
    listed = command.parser(verbs, "comments", "The comments on a page: open threads, or one")
    listed.add_argument("name", help="the page")
    listed.add_argument("thread", nargs="?", default="", help="a thread's id, or a comment's")
    listed.add_argument("--all", action="store_true", help="resolved threads too")
    listed.set_defaults(func=_cmd_comments)

    reply = command.parser(verbs, "reply", "Answer a comment on a page, in its thread")
    reply.add_argument("name", help="the page")
    reply.add_argument("thread", help="the thread's id, or a comment's")
    reply.add_argument("body", help="the reply, or - to read it from stdin")
    reply.add_argument("--resolve", action="store_true", help="and resolve the thread")
    reply.add_argument("--as", dest="as_name", default="", help="sign as this, not your brief name")
    reply.set_defaults(func=_cmd_reply)

    for name, summary, run in (
        ("resolve", "Resolve a thread on a page", _changing(_resolve, "resolved")),
        ("reopen", "Reopen a resolved thread on a page", _changing(_reopen, "reopened")),
    ):
        verb = command.parser(verbs, name, summary)
        verb.add_argument("name", help="the page")
        verb.add_argument("thread", help="the thread's id, or a comment's")
        verb.set_defaults(func=run, as_name="")
