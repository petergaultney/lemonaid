"""Which PRs a brief owns, and who owns the PRs around it.

A brief owns a PR when it specified an open task naming the PR, or its brief watches the PR
in the author's role, the role `watch --self` derives. Holding a task is not owning its PR:
an author may hand its task to its parent for a while, and the PR stays the author's. A
parent's or a mention's watch doesn't own a PR either.
"""

import sqlite3
import typing as ty
from collections import abc
from pathlib import Path

from ... import brief, pr_url
from ...lineage import links
from ...log import get_logger
from ...watch import pr_roles, roles, subscriptions
from ..model import associations, holding, identities
from . import live

_log = get_logger("tasks.pr_owners")

_GONE = frozenset({"MERGED", "CLOSED"})

Key = tuple[str, str]


def _url(key: Key) -> str:
    return f"https://{pr_url.HOST}/{key[0]}/pull/{key[1]}".lower()


def authored(
    conn: sqlite3.Connection, lemon_ids: abc.Iterable[str], vaults: tuple[Path, ...]
) -> dict[str, dict[str, Key]]:
    """The PRs each lemon's brief watches as their author, by Lemon-ID, each URL with the
    key its snapshot is fetched by."""
    found: dict[str, dict[str, Key]] = {}
    for lemon_id in lemon_ids:
        try:
            path = brief.lemon.brief_of(conn, lemon_id)
            text = path.read_text() if path else ""
        except (LookupError, ValueError, OSError) as error:
            _log.warning("Skipping brief of %s: %s", lemon_id, error)
            continue

        if not path:
            continue

        children = pr_roles.children_author(lemon_id, path.parent, vaults)
        specs = subscriptions.report(
            text, path.parent, lemon_id, vaults, children, link_nudge=False
        ).specs
        found[lemon_id] = {
            _url(key): key
            for spec in specs
            if spec.kind == "pr" and spec.role == roles.AUTHOR
            for key in [(spec.target[0], spec.target[1])]
        }
    return found


def _open_prs(conn: sqlite3.Connection) -> list[tuple[str, Key, sqlite3.Row]]:
    return [
        (_url(key), key, row)
        for row in conn.execute(
            "SELECT task_id, spec_brief_id, subject_url FROM tasks WHERE lifecycle != 'closed'"
            " AND subject_url != '' ORDER BY created_at, task_id"
        )
        if (key := pr_url.parse(row["subject_url"]))
    ]


def facts(
    conn: sqlite3.Connection,
    key: str,
    now: float,
    watched: ty.Mapping[str, ty.Mapping[str, Key]],
    pr: abc.Callable[[Key], ty.Any],
) -> list[live.Fact]:
    """`owned_prs`, one URL per line, leaving out PRs the scout host knows are merged or
    closed; and `others_prs`, one line per PR known to be open that the brief doesn't own,
    on a task it holds or observes or that one of its children specified: the URL, then the
    Lemon-IDs of its owners. *watched* is `authored`."""
    lemon_id = identities.current(conn, key) or key
    tasks = _open_prs(conn)
    keys = {
        **{url: k for found in watched.values() for url, k in found.items()},
        **{url: k for url, k, _ in tasks},
    }
    states = {url: getattr(pr(k), "state", "") for url, k in keys.items()}
    owners = {
        url: list(
            dict.fromkeys(
                [
                    *(
                        identities.current(conn, row["spec_brief_id"]) or row["spec_brief_id"]
                        for found, _, row in tasks
                        if found == url and row["spec_brief_id"]
                    ),
                    *(who for who, found in watched.items() if url in found),
                ]
            )
        )
        for url in keys
    }
    owned = [url for url, people in owners.items() if lemon_id in people]
    near = {
        *(t["task_id"] for t in holding.held_by(conn, lemon_id)),
        *associations.observed_of(conn, lemon_id),
    }
    children = set(links.children_of(conn, lemon_id))
    others = dict.fromkeys(
        url
        for url, _, row in tasks
        if url not in owned
        and states[url] == "OPEN"
        and (
            row["task_id"] in near
            or (identities.current(conn, row["spec_brief_id"]) or row["spec_brief_id"]) in children
        )
    )
    return [
        live.fact(
            "brief",
            key,
            "owned_prs",
            "\n".join(url for url in owned if states[url] not in _GONE),
            now,
        ),
        live.fact(
            "brief",
            key,
            "others_prs",
            "\n".join(" ".join([url, *owners[url]]) for url in others),
            now,
        ),
    ]
