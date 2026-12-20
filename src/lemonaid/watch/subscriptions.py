"""Read a brief's watch commands and its automatic subscriptions without executing shell text."""

import argparse
import dataclasses
import functools
import re
import shlex
from collections import abc
from pathlib import Path

from ..brief import (
    doc_table,
    identity,
    invisible,
    lemon_table,
    output_doc,
    pr_mentions,
    pr_table,
    sections,
    status,
    waiters,
)
from ..messages import mailbox_command
from ..plugins import running
from ..sources import host
from . import (
    briefs_cli,
    command_cli,
    doc_cli,
    file_cli,
    mentions_cli,
    notifications_wait_cli,
    pr_cli,
    repo_cli,
    reviews_cli,
    roles,
    source_cli,
)


class Problem(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise Problem(message)

    def exit(self, status: int = 0, message: str | None = None) -> None:
        raise Problem(message or "Use a watch command, not --help")


@dataclasses.dataclass(frozen=True)
class Subscription:
    kind: str
    target: tuple[str, ...]
    me: str = ""
    legacy: tuple[str, ...] = ()
    interval: float = 5
    quiet: float = 2
    edits: bool = False
    head: str = ""
    comments: bool = False
    ci: bool = False
    to: frozenset[str] = frozenset({"merge", "done"})
    orphans: bool = False
    ignore_removed: bool = False
    skip_outdated: bool = False
    skip_resolved: bool = False
    labels: tuple[str, ...] = ()
    exclude_authors: tuple[str, ...] = ()
    pushes: bool = False
    backlog: bool = False
    state_dir: Path | None = None
    lemons: tuple[lemon_table.Row, ...] = ()
    needs: bool = False
    role: str = ""  # a PR's, see watch/roles.py
    deadline: str = ""  # a file watch's
    mentioned: bool = False  # the brief links to this PR, so its merge or close asks about that
    args: tuple[str, ...] = ()  # a watch source's, for its plugin
    brief_done: bool = False  # the brief's Status is done, which a watch source may end on

    @property
    def source(self) -> str:
        return f"{self.kind}: {', '.join(self.target)}"

    @property
    def key(self) -> tuple[str, tuple[str, ...]]:
        return self.kind, self.target


@functools.cache
def _parser() -> _Parser:
    parser = _Parser(allow_abbrev=False)
    sub = parser.add_subparsers(dest="kind", required=True)
    for module in (
        doc_cli,
        file_cli,
        command_cli,
        pr_cli,
        repo_cli,
        reviews_cli,
        mentions_cli,
        notifications_wait_cli,
        briefs_cli,
    ):
        module.add_parser(sub)
    return parser


def _parse(command: str, parent: str, me: str, cwd: Path) -> Subscription | None:
    command = re.sub(r"--head\s+<[^>]+>", "", command)
    words = shlex.split(command)
    if mailbox_command.is_watch(words) or words[:3] in [
        ["lemonaid", "wait", "--self"],
        ["lemonaid", "watch", "--self"],
    ]:
        return None

    if words[:2] != ["lemonaid", "watch"]:
        raise Problem(f"Not a lemonaid watch subscription: {command}")

    if found := source_cli.subscription(words[2:]):
        source, given = found
        try:
            target = host.check(source, given.args)
        except running.Failed as error:
            raise Problem(f"{source.name}: {error}") from None

        return Subscription(source.name, target, given.me or me, interval=1, args=given.args)

    args = _parser().parse_args(words[2:])
    if args.status or not getattr(args, "wait", True):
        raise Problem(f"Use the --wait form: {command}")

    kind = args.kind
    if kind == "pr":
        repo, number = args.wait
        repo = repo or args.repo
        if not repo:
            raise Problem("PR subscriptions need a URL or --repo owner/name")
        target = (repo, str(number))
    elif kind == "repo":
        target = (args.wait,)
    elif kind in ("reviews", "mentions", "notifications"):
        target = reviews_cli.target(args.scope)
    elif kind == "briefs":
        target = (parent if args.use_self else args.lemon,)
    elif kind == "command":
        target = (str(args.wait),)
    else:
        paths = args.wait if kind == "file" else [args.wait]
        target = tuple(str((cwd / path.expanduser()).resolve()) for path in paths)
    values = {
        name: getattr(args, name)
        for name in (
            "interval",
            "quiet",
            "edits",
            "head",
            "comments",
            "ci",
            "orphans",
            "ignore_removed",
            "skip_outdated",
            "skip_resolved",
            "pushes",
            "backlog",
            "state_dir",
            "role",
            "deadline",
        )
        if hasattr(args, name) and getattr(args, name) is not None
    }
    if kind == "pr" and getattr(args, "role", "") == "author":
        values["comments"] = True

    if kind == "repo":
        values["labels"], values["exclude_authors"] = tuple(args.label), tuple(args.exclude_author)
    values["to"] = (
        frozenset(args.to or (briefs_cli.orphan_to() if args.orphans else briefs_cli.CHILD_TO))
        if kind == "briefs"
        else Subscription.to
    )
    return Subscription(kind, target, args.me or me, tuple(getattr(args, "legacy", ())), **values)


@dataclasses.dataclass(frozen=True)
class Reading:
    specs: tuple[Subscription, ...]
    problems: tuple[str, ...]


def report(
    text: str,
    cwd: Path,
    owner: str = "",
    vaults: tuple[Path, ...] = (),
    children_prs: abc.Set[tuple[str, ...]] = frozenset(),
    link_nudge: bool = True,
    brief: Path | None = None,
) -> Reading:
    """*children_prs* are the PRs this lemon's children author, which make it their parent.

    With *link_nudge*, every other PR the brief links to is watched for its merge or close.
    *brief*, the file *text* was read from, is watched for comments, and its HTML comments,
    where a comment tool keeps them, are read as no part of it.
    """
    text = invisible.removed(text)
    problems = []
    try:
        parent = identity.read(text) or owner
    except ValueError as error:
        parent = owner
        problems.append(str(error))
    name = identity.brief_name(parent) or parent
    me = f"{name} (Author)"
    # A reply signed with the bare Brief-ID name is the lemon's own too.
    bare = (name,) if name else ()
    specs: dict[tuple[str, tuple[str, ...]], Subscription] = {}
    reviews: dict[tuple[str, ...], Path] = {}
    for command in waiters.commands(text):
        try:
            spec = _parse(command, parent, me, cwd)
        except (ValueError, TypeError) as error:
            problems.append(f"{command}: {error}")
            continue

        if spec and all(spec.target):
            specs[spec.key] = spec
    for section in sections.behavior(text):
        if section.heading.lower() == "prs":
            rows, errors = pr_table.parse(section.body)
            problems.extend(errors)
            for row in rows:
                if found := pr_table.target(row.pr):
                    key = ("pr", found)
                    old = specs.get(key, Subscription("pr", found, me, interval=60))
                    specs[key] = dataclasses.replace(old, comments=True)
                if path := doc_table.path_of(row.review, vaults):
                    if found:
                        reviews[found] = path.resolve()
                    key = ("doc", (str(path.resolve()),))
                    old = specs.get(key, Subscription("doc", key[1], me, interval=1, quiet=20))
                    # reviewers write findings and verdicts in the body, so a Docs row can't turn edits off
                    specs[key] = dataclasses.replace(
                        old, legacy=tuple(dict.fromkeys((*old.legacy, *bare))), edits=True
                    )
        elif section.heading.lower() == "docs":
            problems.extend(doc_table.parse(section.body)[1])
        elif section.heading.lower() == "lemons":
            problems.extend(lemon_table.parse(section.body)[1])
    for row in doc_table.rows(text):
        key = ("doc", (str(row.path),))
        old = specs.get(key, Subscription("doc", key[1], me, interval=1, quiet=20))
        specs[key] = dataclasses.replace(
            old,
            legacy=tuple(dict.fromkeys((*old.legacy, *bare))),
            edits=old.edits or row.watch == doc_table.Watch.ALL_EDITS,
        )
    if brief:
        key = ("doc", (str(brief.resolve()),))
        specs.setdefault(key, Subscription("doc", key[1], me, legacy=bare, interval=1, quiet=20))
    for found in pr_mentions.nudged(text) if link_nudge else ():
        key = ("pr", found)
        old = specs.get(key, Subscription("pr", found, me, interval=60, role=roles.MENTION))
        specs[key] = dataclasses.replace(old, mentioned=True)
    output = output_doc.read(text)
    done = status.split(text).status == "done"
    for key, spec in specs.items():
        if spec.args and done:
            specs[key] = dataclasses.replace(spec, brief_done=True)
        if spec.kind == "pr":
            review = reviews.get(spec.target)
            specs[key] = dataclasses.replace(
                spec,
                role=roles.derive(
                    spec.role,
                    spec.me,
                    review is not None and output is not None and review == output.resolve(),
                    spec.target in children_prs,
                ),
            )
    if parent:
        key = ("briefs", (parent,))
        specs[key] = dataclasses.replace(
            specs.get(key) or Subscription("briefs", (parent,), me),
            lemons=tuple(lemon_table.rows(text)),
        )
    return Reading(tuple(specs.values()), tuple(problems))


def read(
    text: str,
    cwd: Path,
    owner: str = "",
    vaults: tuple[Path, ...] = (),
    link_nudge: bool = True,
    brief: Path | None = None,
) -> list[Subscription]:
    return list(report(text, cwd, owner, vaults, link_nudge=link_nudge, brief=brief).specs)
