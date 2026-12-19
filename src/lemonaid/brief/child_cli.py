"""`brief new --child`: write a brief for a lemon that hasn't started, attached to no one.

The new lemon joins its parent's groups. The parent passes the printed path as `--brief` to `place open` or `lemon start`.
"""

import argparse
import datetime
import json
import sqlite3
import sys
from pathlib import Path

from .. import groups, home
from ..config import load_config
from ..inbox import db
from ..tasks.briefs import options_cli
from ..tasks.model import ledger
from ..watch import children_waiter
from . import (
    child,
    child_naming,
    created,
    frontmatter,
    identity,
    lemon,
    name_words,
    name_words_cli,
    review_link,
    store,
)


def _responsible(conn: sqlite3.Connection, parent_id: str) -> tuple[str, ...]:
    """The parent brief's `responsible-parties`, or none when it has no such list."""
    path = lemon.brief_of(conn, parent_id)
    try:
        found = frontmatter.fields(path.read_text()).get("responsible-parties") if path else None
    except (OSError, ValueError):
        found = None
    return tuple(str(p) for p in found) if isinstance(found, list) else ()


def _parent(target: str) -> tuple[str, str]:
    """(Lemon-ID, tmux session) of the lemon *target* names, `self` being the caller."""
    with db.connect() as conn:
        if target == "self":
            channel = lemon.self_channel(conn)
            found = db.get_by_channel(conn, channel, unread_only=False)
            tmux_session = found.metadata.get("tmux_session") if found else ""
            return lemon.own_id(conn, channel), tmux_session or ""

        found = lemon.lemon_id(conn, target)
        try:
            return found, lemon.attachment(conn, target).tmux_session
        except LookupError:
            return found, ""


def _create(args: argparse.Namespace, today: datetime.date) -> tuple[Path, str, str, dict]:
    """(path, Lemon-ID, parent Lemon-ID, task disposition) of the new brief."""
    output_doc = args.output_doc or args.review_doc
    body = child.template(child.PACKAGED_DIR, child.user_dir(), args.template)
    config = load_config()
    vaults = config.brief.vaults
    values = {
        **(child.pr_values(args.pr, args.repo) if args.pr else {}),
        **(child.output_doc_values(output_doc, vaults) if output_doc else {}),
        **({"author": args.author} if args.author else {}),
    }
    try:
        parent = _parent(args.parent)
    except (LookupError, ValueError, store.ChangedUnderneath) as cause:
        raise child.Problem(f"--parent {args.parent}: {cause}") from None

    with db.connect() as conn:
        stamp = created.now(created.by(conn))
        responsible = _responsible(conn, parent[0])
        words = (
            name_words_cli.given(args)
            if args.name_words
            else name_words_cli.of_parent(conn, parent[0])
        )
        if args.semantic_name and not child_naming.eligible(config.brief, conn, parent[0]):
            raise child.Problem(child_naming.REFUSAL)

        try:
            task_plan = options_cli.plan(
                conn,
                args,
                sponsor=parent[0],
                actor=options_cli.caller(conn),
                enabled=config.tasks.enabled,
                template=args.template,
                existing_task_templates=config.tasks.existing_task_templates,
                attached=False,
                subject_url=values.get("pr_url", ""),
            )
        except ledger.Refused as cause:
            raise child.Problem(str(cause)) from None
    values = {
        **values,
        "task_rule": child.task_rule(task_plan.mode if task_plan else "", args.author),
    }
    title = args.title.strip()
    name = store.slug(args.slug or title)
    area = args.area.strip()
    if args.semantic_name and not args.name_words and words == name_words.NONE:
        draft = child.render(
            body, title, "", parent, today, values, area, values.get("output_doc", ""), stamp
        )
        words = child_naming.suggestions(config.brief.child_name_command, draft)
    try:
        planned = store.new_lemon_id(
            store.briefs_dir() / f"{today.isoformat()}-{name}.md", words=words
        )
    except ValueError as e:
        raise child.Problem(str(e)) from None
    text = child.render(
        body, title, planned, parent, today, values, area, values.get("output_doc", ""), stamp
    )  # fails before any file
    try:
        path = store.create_named(name, today, lambda _: text, responsible)
    except FileExistsError as e:
        raise child.Problem(f"{e.filename} already exists") from None

    try:
        with db.connect() as conn:
            lemon_id = identity.ensure(conn, path, regenerate_on_collision=True, words=words)
        if lemon_id != planned:
            store.edit(
                path,
                lambda _: child.render(
                    body,
                    title,
                    lemon_id,
                    parent,
                    today,
                    values,
                    area,
                    values.get("output_doc", ""),
                    stamp,
                ),
            )
        with db.connect() as conn:
            groups.sync.join_parents(conn, lemon_id, parent[0])
    except BaseException:
        path.unlink(missing_ok=True)
        raise

    if "pr_url" in values and "output_doc_link" in values:
        linked = review_link.link(
            (parent[0], args.author), values["pr_url"], values["output_doc_link"]
        )
        for brief in linked.briefs:
            print(f"{brief}: {values['pr_label']}'s Review is now {output_doc}", file=sys.stderr)
        for target in linked.unknown:
            print(
                f"--author {target} names no lemon, so its PR row was left alone", file=sys.stderr
            )
    if args.semantic_name:
        if not args.json:
            print(f"Brief-ID: {lemon_id}", file=sys.stderr)
    else:
        name_words_cli.report(words, lemon_id)
    if task_plan is None:
        return path, lemon_id, parent[0], {}

    with db.connect() as conn:
        task = options_cli.register(
            conn, task_plan, path, lemon_id, parent[0], title, link_parent=True
        )
    return path, lemon_id, parent[0], task


def given(args: argparse.Namespace) -> list[str]:
    """The --child options *args* sets, which mean nothing without --child."""
    defaults = {"template": "child", "parent": "self"}
    return (["--semantic-name"] if args.semantic_name else []) + [
        f"--{name.replace('_', '-')}"
        for name in (
            "template",
            "slug",
            "parent",
            "area",
            "pr",
            "repo",
            "output_doc",
            "review_doc",
            "author",
        )
        if getattr(args, name) != defaults.get(name, "")
    ]


def cmd(args: argparse.Namespace) -> None:
    try:
        if paused := home.layout.paused():
            raise child.Problem(paused)

        if args.review_doc:
            print("--review-doc is deprecated; use --output-doc", file=sys.stderr)

        path, lemon_id, parent_id, task = _create(args, datetime.date.today())
    except options_cli.Unregistered as problem:
        options_cli.report(problem, args.json)
        sys.exit(1)
    except (child.Problem, ValueError, store.ChangedUnderneath) as problem:
        if args.json:
            print(json.dumps({"error": str(problem)}, ensure_ascii=False))
        else:
            print(problem, file=sys.stderr)
        sys.exit(1)

    if args.json:
        result = {
            "path": str(path),
            "lemon_id": lemon_id,
            "parent": parent_id,
            **task,
            "error": None,
        }
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(path)
        if "task_id" in task:
            print(f"task:{task['task_id']}", file=sys.stderr)

    print(children_waiter.reminder(), file=sys.stderr)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("--child", "a brief for a lemon not started yet")
    group.add_argument(
        "--child",
        action="store_true",
        help="Write an unattached brief for --brief on `place open` or `lemon start`",
    )
    group.add_argument(
        "--template",
        default="child",
        help="A template in <lemons dir>/brief-templates/ or packaged (child, review)",
    )
    group.add_argument("--slug", default="", help="The filename's slug, instead of the title's")
    group.add_argument(
        "--parent",
        default="self",
        metavar="LEMON",
        help="Its parent: self (the default), a Lemon-ID, channel, or brief",
    )
    group.add_argument(
        "--area",
        default="",
        help="The part of the project the work is in (apps/checkout-flow), shown after the project",
    )
    group.add_argument("--pr", default="", help="A PR URL, or a number with --repo ($pr_*)")
    group.add_argument("--repo", default="", help="owner/name, for a --pr number")
    group.add_argument(
        "--output-doc",
        default="",
        help="The document the work produces: recorded as `Output-Doc:` ($output_doc*)",
    )
    group.add_argument("--review-doc", default="", help=argparse.SUPPRESS)
    group.add_argument(
        "--author",
        default="",
        metavar="LEMON",
        help="The PR's author, if not the parent; $tell names it too",
    )
    child_naming.add_argument(group)
    options_cli.add_arguments(parser)
