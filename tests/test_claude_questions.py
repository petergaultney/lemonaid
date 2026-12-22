"""Claude's AskUserQuestion: the pending question read from a transcript, and the dialog's keys."""

import json

from lemonaid.front_end.interface import Press
from lemonaid.harness.claude import questions
from lemonaid.harness.questions import Answer, Asked, Question, Step

COLOR = {
    "question": "Which color?",
    "header": "Color",
    "options": [{"label": "Red", "description": "warm"}, {"label": "Blue"}],
    "multiSelect": False,
}
PETS = {
    "question": "Which pets?",
    "header": "Pets",
    "options": [{"label": "Cat"}, {"label": "Dog"}, {"label": "Fish"}],
    "multiSelect": True,
}
Q_COLOR = Question("Which color?", "Color", (("Red", "warm"), ("Blue", "")), False)
Q_PETS = Question("Which pets?", "Pets", (("Cat", ""), ("Dog", ""), ("Fish", "")), True)


def _asked(tool_id: str, *asked: dict) -> dict:
    return {
        "type": "assistant",
        "message": {
            "content": [
                {
                    "type": "tool_use",
                    "id": tool_id,
                    "name": "AskUserQuestion",
                    "input": {"questions": list(asked)},
                }
            ]
        },
    }


def _answered(tool_id: str) -> dict:
    return {
        "type": "user",
        "message": {"content": [{"type": "tool_result", "tool_use_id": tool_id, "content": "ok"}]},
    }


def _transcript(tmp_path, *records: dict):
    path = tmp_path / "t.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    return path


def test_pending_reads_every_question_of_the_unanswered_call(tmp_path):
    path = _transcript(tmp_path, _asked("a", COLOR), _answered("a"), _asked("b", COLOR, PETS))

    assert questions.pending(path) == Asked("b", (Q_COLOR, Q_PETS))


def test_an_answered_call_or_no_call_is_nothing_pending(tmp_path):
    assert questions.pending(_transcript(tmp_path, _asked("a", COLOR), _answered("a"))) is None
    assert questions.pending(tmp_path / "missing.jsonl") is None


def test_only_a_successful_result_for_the_call_counts_as_taken(tmp_path):
    refused = _answered("a")
    refused["message"]["content"][0]["is_error"] = True

    assert questions.result(_transcript(tmp_path, _asked("a", COLOR), _answered("a")), "a") is True
    assert questions.result(_transcript(tmp_path, _asked("a", COLOR), refused), "a") is False
    assert (
        questions.result(_transcript(tmp_path, _asked("a", COLOR), _asked("b", COLOR)), "a") is None
    )
    assert questions.result(tmp_path / "missing.jsonl", "a") is None


def test_one_single_select_question_is_one_digit():
    assert questions.plan([Q_COLOR], [Answer((1,), "")]) == [Step(Q_COLOR, (Press("2"),))]


def test_typed_text_takes_the_number_after_the_options_and_enter():
    (step,) = questions.plan([Q_COLOR], [Answer((), "teal,\nwith  a 2;")])

    assert step.presses == (Press("3"), Press("teal, with  a 2;", text=True), Press("Enter"))


def test_multi_select_toggles_then_goes_down_to_type_and_on_to_the_row_under_it():
    step, _ = questions.plan([Q_PETS], [Answer((0, 2), "kiwi")])

    assert step.presses == (
        Press("1"),
        Press("3"),
        *[Press("Down")] * 3,
        Press("kiwi", text=True),
        Press("Down"),
        Press("Enter"),
    )


def test_multi_select_with_nothing_typed_goes_straight_down_to_the_row_under_it():
    step, _ = questions.plan([Q_PETS], [Answer((1,), "")])

    assert step.presses == (Press("2"), *[Press("Down")] * 4, Press("Enter"))


def test_a_lone_multi_select_question_may_or_may_not_get_a_submit_tab():
    _, tab = questions.plan([Q_PETS], [Answer((1,), "")])

    assert tab == Step(None, (Press("Enter"),), optional=True)


def test_several_questions_end_on_the_submit_tab():
    steps = questions.plan([Q_COLOR, Q_PETS], [Answer((0,), ""), Answer((1,), "")])

    assert [s.question for s in steps] == [Q_COLOR, Q_PETS, None]
    assert steps[-1].presses == (Press("Enter"),)


def test_answers_that_dont_fit_say_why():
    assert "takes one answer" in str(questions.plan([Q_COLOR], [Answer((0,), "also")]))
    assert "no such option" in str(questions.plan([Q_COLOR], [Answer((5,), "")]))
    assert "no answer" in str(questions.plan([Q_PETS], [Answer((), " ")]))
    assert "take 1 answers" in str(questions.plan([Q_COLOR], []))
