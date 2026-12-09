import dataclasses
import os
from pathlib import Path

from lemonaid.inbox import db
from lemonaid.lemon_facts import facts
from lemonaid.tasks.checker.default import rules
from lemonaid.tasks.inspection import cases, inspector
from lemonaid.tasks.model import holding, ledger
from lemonaid.watch import pr_activity

from ..shared import new_task

_NOW = 1_800_000_000.0
_PR = "https://github.com/o/r/pull/7"
_PARENT_PR = "https://github.com/o/r/pull/8"
_MERGE = "---\ntype: Brief\nstatus: merge\n---\n# Work\n"


def _watching(*urls: str, status: str = "merge") -> str:
    lines = "".join(f"- `lemonaid watch pr --wait {url} --once --comments`\n" for url in urls)
    return f"---\ntype: Brief\nstatus: {status}\n---\n# Work\n\n## Watching\n\n{lines}"


def _seen(lemon_id: str, **changes) -> facts.Facts:
    return dataclasses.replace(
        facts.Facts(
            lemon_id=lemon_id,
            channel=f"claude:{lemon_id}",
            brief=f"/{lemon_id}.md",
            status="",
            parent="",
            archived=False,
            snoozed=False,
            state="listening",
            state_detail="",
            harness_running=True,
            mailbox_waiter=True,
            pane=None,
            waiters_listed=[],
            waiters_running=[],
            messages_queued=0,
            exited_at=None,
            exit_reason="",
            last_activity=_NOW - 3600,
            recent_starts=0,
        ),
        **changes,
    )


def _brief(conn, brief_id: str, text: str = "# Work\n") -> None:
    path = Path(os.environ["LEMONAID_BRIEFS_DIR"]) / f"{brief_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    conn.execute(
        "INSERT OR REPLACE INTO lemon_identities (lemon_id, path) VALUES (?, ?)",
        (brief_id, str(path)),
    )
    conn.commit()


def _task(conn, brief_id: str, url: str = "", request: str = "") -> str:
    task = new_task(
        conn, brief_id=brief_id, subject_url_text=url, request_id=request or f"t-{brief_id}"
    )
    with ledger.transaction(conn):
        holding.attach(conn, brief_id, brief_id, 100.0)
    return task


def _grove(conn, parent_text: str = _MERGE, kid_text: str = "# Work\n") -> str:
    _brief(conn, "Mom.parent", parent_text)
    _brief(conn, "Kid.one", kid_text)
    conn.execute(
        "INSERT INTO lemon_parents (lemon_id, parent_id, linked_at)"
        " VALUES ('Kid.one', 'Mom.parent', 0)"
    )
    conn.commit()
    _task(conn, "Mom.parent")
    return _task(conn, "Kid.one", _PR)


def _snapshot(state: str) -> pr_activity.Snapshot:
    return pr_activity.Snapshot("abc", state, False, "", [], "main", "MERGEABLE", [])


def _run(conn, *seen: facts.Facts, merged: frozenset[str] = frozenset()) -> dict[str, str]:
    """Every PR is open but those numbered in *merged*."""
    found = {s.lemon_id: s for s in seen}
    inspector.run(
        conn,
        _NOW,
        rules.respond,
        {},
        inspector.Observers(
            lambda _conn: found,
            lambda key: _snapshot("MERGED" if key[1] in merged else "OPEN"),
        ),
    )
    return {
        c["target"]: c["reason"]
        for c in cases.open_cases(conn)
        if c["obligation"] == "status-claim"
    }


def test_a_parent_holding_merge_for_its_childs_pr_is_told_whose_pr_it_is():
    with db.connect() as conn:
        _grove(conn)
        told = _run(conn, _seen("Mom.parent"), _seen("Kid.one"))

    assert list(told) == ["Mom.parent"]
    assert f"{_PR} is Kid.one's" in told["Mom.parent"]


def test_a_parents_merge_on_its_own_pr_stands_beside_its_childrens():
    with db.connect() as conn:
        _grove(conn)
        _task(conn, "Mom.parent", _PARENT_PR, "parent-pr")
        told = _run(conn, _seen("Mom.parent"), _seen("Kid.one"))

    assert told == {}


def test_a_pr_the_parent_watches_as_its_author_is_its_own():
    with db.connect() as conn:
        _grove(conn, _watching(_PARENT_PR))
        told = _run(conn, _seen("Mom.parent"), _seen("Kid.one"))

    assert told == {}


def test_watching_its_childs_pr_as_parent_doesnt_make_it_the_parents():
    with db.connect() as conn:
        _grove(conn, _watching(_PR), _watching(_PR, status=""))
        told = _run(conn, _seen("Mom.parent"), _seen("Kid.one"))

    assert list(told) == ["Mom.parent"]
    assert f"{_PR} is Kid.one's" in told["Mom.parent"]


def test_a_merged_child_pr_is_no_evidence():
    with db.connect() as conn:
        _grove(conn)
        told = _run(conn, _seen("Mom.parent"), _seen("Kid.one"), merged=frozenset({"7"}))

    assert told == {}


def test_a_merged_pr_of_the_parents_own_doesnt_shield_it():
    with db.connect() as conn:
        _grove(conn)
        _task(conn, "Mom.parent", _PARENT_PR, "parent-pr")
        told = _run(conn, _seen("Mom.parent"), _seen("Kid.one"), merged=frozenset({"8"}))

    assert list(told) == ["Mom.parent"]


def test_a_child_pr_task_handed_to_its_parent_stays_the_childs():
    with db.connect() as conn:
        kid_task = _grove(conn, kid_text=_watching(_PR))
        _task(conn, "Kid.one", "", "kid-other")
        with ledger.transaction(conn):
            state = ledger.state(conn, kid_task)
            holding.assign(
                conn,
                kid_task,
                state["revision"],
                "brief:Mom.parent",
                "look",
                True,
                "Kid.one",
                "hand-up",
                200.0,
            )
        told = _run(conn, _seen("Mom.parent"), _seen("Kid.one"))

    assert list(told) == ["Mom.parent"]  # the author's own `merge` stands
    assert f"{_PR} is Kid.one's" in told["Mom.parent"]


def test_a_merge_with_no_other_lemons_pr_known_isnt_judged_transitive():
    with db.connect() as conn:
        _brief(conn, "Mom.parent", _MERGE)
        _task(conn, "Mom.parent")
        told = _run(conn, _seen("Mom.parent"))

    assert told == {}


def test_the_challenge_clears_once_the_parent_drops_merge():
    with db.connect() as conn:
        _grove(conn)
        first = _run(conn, _seen("Mom.parent"), _seen("Kid.one"))
        _brief(conn, "Mom.parent", "# Work\n")
        after = _run(conn, _seen("Mom.parent"), _seen("Kid.one"))

    assert list(first) == ["Mom.parent"] and "Mom.parent" not in after
