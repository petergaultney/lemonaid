import pytest

from lemonaid.tasks.checker import checker_input, corpus
from lemonaid.tasks.checker.default import rules

from ..shared import brief_says, fact, idle, snapshot, task

_PR = "https://github.com/o/r/pull/7"


def _claims(task_id: str = "t1", held: str = "t1", **brief: str | None) -> list[tuple[str, ...]]:
    facts = [
        *(f for f in idle() if f["kind"] == "lemon"),
        *brief_says(status="merge", held=held),
        *(
            fact("brief", "Work.alpha", k, v or "", "unknown" if v is None else "known")
            for k, v in {"owned_prs": "", "others_prs": f"{_PR} Kid.one", **brief}.items()
        ),
    ]
    [one] = corpus.inputs([corpus._snapshot(snapshot([task(task_id=task_id)], facts), 0)])
    return [
        r
        for r in rules.evaluate(checker_input.read(one.text))
        if r[0] == "challenge" and r[2] == "status-claim"
    ]


def test_a_brief_holding_several_tasks_is_told_once_on_its_first():
    assert len(_claims("t1", held="t2 t1")) == 1
    assert _claims("t2", held="t2 t1") == []


def test_a_task_awaiting_its_completion_check_doesnt_take_the_message():
    assert len(_claims("t2", held="t1 t2", held_checking="t1")) == 1


@pytest.mark.parametrize(
    "brief",
    [
        {"owned_prs": None},
        {"others_prs": None},
        {"others_prs": _PR},  # no owner known
        {"others_prs": f"{_PR} Work.alpha"},
        {"owned_prs": "https://github.com/o/r/pull/8"},
    ],
)
def test_an_unknown_or_owned_pr_never_supports_the_challenge(brief):
    assert _claims(**brief) == []
