"""Full snapshots of several PRs in one `gh` call, each as `pr_activity.read` returns it.

A batch GitHub refuses, or answers with any error, is read again in halves, so one
unreadable PR costs only itself. A batch GitHub never answered is given up: halves would
fail the same way, each after its own timeout.
"""

import itertools
import json
import typing as ty
from collections import abc

from . import github_api, pr_activity

Key = tuple[str, int]  # ("owner/name", number)

SIZE = 5  # GitHub gives up on a query after 10 seconds; 4 PRs measured 3.3 and 8 measured 5
_Item = ty.TypeVar("_Item")


def _repository(repo: str, fields: str) -> str:
    owner, _, name = repo.partition("/")
    return f"repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{ {fields} }}"


def _inlined(fields: str, number: int, after: str) -> str:
    """*fields* with its variables' values, since the PRs of one query can't share variables."""
    return fields.replace("$number", str(number)).replace("$after", json.dumps(after or None))


def _ask(items: list[_Item], query: abc.Callable[[_Item], str]) -> abc.Iterator[tuple[_Item, dict]]:
    """Each item with the repository its query found; an item that could not be read has none."""
    if not items:
        return

    asked = "{ " + " ".join(f"r{i}: {query(item)}" for i, item in enumerate(items)) + " }"
    try:
        data = github_api.ask([], asked)
    except github_api.Unanswered:
        return

    if data is not None:
        yield from ((item, r) for i, item in enumerate(items) if (r := data.get(f"r{i}")))
    elif len(items) > 1 and not github_api.paused():
        half = len(items) // 2
        yield from _ask(items[:half], query)
        yield from _ask(items[half:], query)


def _first_page(key: Key) -> str:
    repo, number = key
    fields = _inlined(pr_activity.PR_FIELDS, number, "")
    return _repository(repo, f"visibility pullRequest(number: {number}) {{ {fields} }}")


class _More(ty.NamedTuple):
    key: Key
    oid: str  # the head whose checks these are, so a push between pages can't mix two heads
    after: str


def _later_page(more: _More) -> str:
    repo, number = more.key
    rollup = _inlined(pr_activity.ROLLUP, number, more.after)
    return _repository(
        repo, f"object(oid: {json.dumps(more.oid)}) {{ ... on Commit {{ {rollup} }} }}"
    )


def _head(repository: dict) -> dict:
    return repository["pullRequest"]["commits"]["nodes"][0]["commit"]


def _unread(key: Key, oid: str, page: dict) -> list[_More]:
    info = page["pageInfo"]
    return [_More(key, oid, info["endCursor"])] if info["hasNextPage"] else []


def read(keys: abc.Sequence[Key]) -> dict[Key, dict]:
    """Each PR's `repository` with every page of its head's checks merged into the first.

    A PR any of whose pages could not be read has no entry.
    """
    found = {key: r for key, r in _ask(list(keys), _first_page) if r.get("pullRequest")}
    pages = {key: pr_activity.contexts(_head(r)) for key, r in found.items()}
    nodes = {key: list(page["nodes"]) for key, page in pages.items()}
    unread = [m for k, page in pages.items() for m in _unread(k, _head(found[k])["oid"], page)]
    while unread:
        answered = {
            more: pr_activity.contexts(r["object"])
            for more, r in _ask(unread, _later_page)
            if (r.get("object") or {}).get("statusCheckRollup")  # the page promised is missing
        }
        for more in unread:
            if more in answered:
                nodes[more.key].extend(answered[more]["nodes"])
            else:
                del found[more.key]
        unread = list(
            itertools.chain.from_iterable(
                _unread(more.key, more.oid, page) for more, page in answered.items()
            )
        )
    for key, r in found.items():
        if rollup := _head(r)["statusCheckRollup"]:
            rollup["contexts"] = {"pageInfo": {"hasNextPage": False}, "nodes": nodes[key]}
    return found
