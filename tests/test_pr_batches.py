import re

import pytest

from lemonaid.watch import github_api, pr_activity, pr_batches, pr_changes


def _page(names, cursor=""):
    return {
        "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor},
        "nodes": [{"name": name} for name in names],
    }


def _pr(oid, page):
    rollup = {"contexts": page} if page else None
    commit = {"oid": oid, "statusCheckRollup": rollup}
    return {"visibility": "PRIVATE", "pullRequest": {"commits": {"nodes": [{"commit": commit}]}}}


def _names(repository):
    commit = repository["pullRequest"]["commits"]["nodes"][0]["commit"]
    return [node["name"] for node in pr_activity.contexts(commit)["nodes"]]


@pytest.fixture
def asked(monkeypatch):
    """Replies for `ask` in order, each a value or an exception, and the queries it was sent."""
    replies, queries = [], []

    def ask(fields, query, *, partial=False):
        queries.append(query)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(github_api, "ask", ask)
    return replies, queries


def test_one_query_reads_every_pr_and_another_all_their_later_checks(asked):
    replies, queries = asked
    replies.extend(
        [
            {
                "r0": _pr("aaa", _page(["a1"], "A")),
                "r1": _pr("bbb", _page(["b1"], "B")),
                "r2": _pr("ccc", None),
            },
            {
                "r0": {"object": {"statusCheckRollup": {"contexts": _page(["a2"])}}},
                "r1": {"object": {"statusCheckRollup": {"contexts": _page(["b2"])}}},
            },
        ]
    )

    found = pr_batches.read([("o/r", 1), ("o/r", 2), ("p/q", 3)])

    assert {key: _names(r) for key, r in found.items()} == {
        ("o/r", 1): ["a1", "a2"],
        ("o/r", 2): ["b1", "b2"],
        ("p/q", 3): [],
    }
    first, later = queries
    assert 'r2: repository(owner: "p", name: "q")' in first and "after: null" in first
    assert 'object(oid: "bbb")' in later and 'after: "B"' in later
    assert not re.search(r"\$\w", first + later)


def test_a_refused_batch_is_halved_until_only_the_bad_pr_is_missing(asked):
    replies, queries = asked
    replies.extend([None, {"r0": _pr("aaa", None)}, None])

    assert list(pr_batches.read([("o/r", 1), ("o/r", 2)])) == [("o/r", 1)]
    assert len(queries) == 3


@pytest.mark.parametrize(
    "later", [None, {"r0": {"object": None}}, {"r0": {"object": {"statusCheckRollup": None}}}]
)
def test_a_pr_whose_later_checks_cannot_be_read_is_left_out(asked, later):
    replies, _ = asked
    replies.extend([{"r0": _pr("aaa", _page(["a1"], "A"))}, later])

    assert pr_batches.read([("o/r", 1)]) == {}


@pytest.mark.parametrize("read", [pr_batches.read, pr_changes.fingerprints])
def test_an_unanswered_batch_is_not_retried_in_halves(asked, read):
    replies, queries = asked
    replies.append(github_api.Unanswered())

    assert read([("o/r", n) for n in range(20)]) == {}
    assert len(queries) == 1
