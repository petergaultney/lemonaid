"""A question a lemon waits on, on its page, answered through its front end."""

import dataclasses
import json

import pytest

from lemonaid.brief import pr
from lemonaid.config import Config
from lemonaid.front_end import interface, pick
from lemonaid.harness import askers
from lemonaid.harness.questions import Answer, Asked, Asker, Question, Step
from lemonaid.inbox import db
from lemonaid.stand import lemon, questions

CHANNEL = "claude:abc"
MARK = chr(0x276F)  # Claude marks its dialog's current choice with it
RULE = chr(0x2500) * 8
COLOR = {
    "question": "Which color?",
    "header": "Color",
    "options": [{"label": "Red", "description": "warm"}, {"label": "Blue"}],
    "multiSelect": False,
}
PETS = {
    "question": "Which pets?",
    "options": [{"label": "Cat"}, {"label": "Dog"}],
    "multiSelect": True,
}
ANSWERED = {
    "type": "user",
    "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_1"}]},
}


@pytest.fixture
def asking(tmp_path):
    transcript = tmp_path / "abc.jsonl"
    call = {
        "type": "tool_use",
        "id": "toolu_1",
        "name": "AskUserQuestion",
        "input": {"questions": [COLOR, PETS]},
    }
    transcript.write_text(json.dumps({"type": "assistant", "message": {"content": [call]}}) + "\n")
    with db.connect() as conn:
        db.add(
            conn,
            channel=CHANNEL,
            message="Permission needed",
            name="worker",
            metadata={"transcript_path": str(transcript), "notification_type": "permission_prompt"},
            switch_source="tmux",
        )
    return transcript


def _dialog(asked: dict, checked: tuple[int, ...] = ()) -> str:
    multi = asked.get("multiSelect")
    labels = [o["label"] for o in asked["options"]] + ["Type something else"]

    def box(at: int) -> str:
        return ("[✔] " if at in checked else "[ ] ") if multi else ""

    return "\n".join(
        [
            f"{MARK} Previously asked: Which color?",
            RULE,
            "  Ask  Color   Pets   Submit",
            f"  {asked['question']}",
            *(
                f"  {MARK if at == 0 else ' '} {at + 1}. {box(at)}{label}"
                for at, label in enumerate(labels)
            ),
            "  ↑/↓ to navigate · esc to cancel",
        ]
    )


SUBMIT = f"{RULE}\n  Color:  Blue\n  {MARK} 1. Submit answers\n    2. Cancel\n  esc to cancel\n"


class _Terminal:
    """A dialog that shows *screens* in turn, moving on when the key in *ends* arrives, and
    records the answer in *transcript* after the last, when one is given."""

    def __init__(self, transcript, screens: list[str], ends: list[str], recorded=ANSWERED) -> None:
        self.transcript, self.screens, self.ends, self.recorded = (
            transcript,
            screens,
            ends,
            recorded,
        )
        self.at = 0
        self.pressed: list[interface.Press] = []
        self.on_press = lambda: None

    def screen(self, row) -> str:
        return self.screens[self.at] if self.at < len(self.screens) else ""

    def press(self, row, keys) -> str:
        (key,) = keys
        self.pressed.append(key)
        self.on_press()
        if self.at < len(self.ends) and key.keys == self.ends[self.at]:
            self.at += 1
            if self.at == len(self.ends) and self.transcript:
                with self.transcript.open("a") as f:
                    f.write(json.dumps(self.recorded) + "\n")
        return ""


def _front_end(monkeypatch, terminal: _Terminal) -> None:
    found = pick.named("tmux")
    assert found is not None
    monkeypatch.setattr(questions, "_POLL_SECONDS", 0)
    monkeypatch.setattr(questions, "_TYPED_PAUSE_SECONDS", 0)
    monkeypatch.setattr(questions, "_RECORDED_TRIES", 2)
    monkeypatch.setattr(
        questions.pick,
        "named",
        lambda name: interface.FrontEnd(
            found.terminal,
            found.open_beside,
            None,
            None,
            screen=terminal.screen,
            press=terminal.press,
        ),
    )


def _row() -> db.Notification:
    with db.connect() as conn:
        row = db.get_by_channel(conn, CHANNEL, unread_only=False)
    assert row is not None
    return row


def _shown(row: db.Notification) -> dict | None:
    return questions.shown(row, askers.of(row.channel))


def _answer(channel: str, asked_id: str, raw: list) -> str:
    return questions.answer(channel, askers.of(channel), asked_id, raw)


def _report(kind: str) -> None:
    with db.connect() as conn:
        db.add(
            conn,
            channel=CHANNEL,
            message="news",
            name="worker",
            metadata={**_row().metadata, "notification_type": kind},
            switch_source="tmux",
        )


def test_the_page_shows_the_question_as_its_words(asking):
    shown = lemon.view(CHANNEL, Config(), pr.no_state)["question"]

    assert shown["id"] == "toolu_1"
    assert shown["answerable"] is True
    assert shown["questions"][0] == {
        "text": "Which color?",
        "header": "Color",
        "options": [{"label": "Red", "description": "warm"}, {"label": "Blue", "description": ""}],
        "multi": False,
    }


def test_opening_the_page_before_a_turn_is_recorded_keeps_the_question(asking):
    with db.connect() as conn:
        db.mark_read_through(conn, CHANNEL, _row().created_at)

    assert _row().asks is False
    assert lemon.view(CHANNEL, Config(), pr.no_state)["question"]["id"] == "toolu_1"


def test_a_later_turn_snooze_or_archive_shows_no_question(asking):
    row = _row()
    for gone in (
        dataclasses.replace(row, turn_at=row.created_at + 1),
        dataclasses.replace(row, status="snoozed"),
        dataclasses.replace(row, status="archived"),
    ):
        assert _shown(gone) is None
    assert _shown(dataclasses.replace(row, turn_at=row.created_at)) is not None


def test_a_newer_report_or_an_answered_call_shows_no_question(asking):
    _report("idle_prompt")
    assert lemon.view(CHANNEL, Config(), pr.no_state)["question"] is None

    _report("permission_prompt")
    with asking.open("a") as f:
        f.write(json.dumps(ANSWERED) + "\n")
    assert lemon.view(CHANNEL, Config(), pr.no_state)["question"] is None


def test_a_front_end_that_cant_press_keys_says_so(asking):
    assert pick.named("wezterm").press is None  # type: ignore[union-attr]
    shown = _shown(dataclasses.replace(_row(), switch_source="wezterm"))

    assert shown is not None
    assert (shown["answerable"], shown["why"]) == (False, questions.CANT)


def test_answering_presses_each_questions_keys_once_its_dialog_shows(asking, monkeypatch):
    terminal = _Terminal(asking, [_dialog(COLOR), _dialog(PETS), SUBMIT], ["2", "Enter", "Enter"])
    _front_end(monkeypatch, terminal)

    said = _answer(CHANNEL, "toolu_1", [{"picked": [1]}, {"picked": [0], "other": "a  b;"}])

    assert said == ""
    assert [p.keys for p in terminal.pressed] == [
        "2", "1", "Down", "Down", "a  b;", "Down", "Enter", "Enter",
    ]  # fmt: skip
    assert _row().is_read


@pytest.mark.parametrize("tab", [True, False])
def test_a_lone_multi_select_question_takes_the_submit_tab_only_if_one_comes(
    asking, monkeypatch, tab
):
    call = json.loads(asking.read_text())
    call["message"]["content"][0]["input"]["questions"] = [PETS]
    asking.write_text(json.dumps(call) + "\n")
    ends = ["Enter", "Enter"] if tab else ["Enter"]
    terminal = _Terminal(asking, [_dialog(PETS), *([SUBMIT] if tab else [])], ends)
    _front_end(monkeypatch, terminal)

    assert _answer(CHANNEL, "toolu_1", [{"picked": [0]}]) == ""
    assert [p.keys for p in terminal.pressed] == ["1", "Down", "Down", "Down", *ends]


def test_an_earlier_question_above_another_dialog_gets_no_keys(asking, monkeypatch):
    terminal = _Terminal(asking, [_dialog(PETS)], [])
    _front_end(monkeypatch, terminal)

    said = _answer(CHANNEL, "toolu_1", [{"picked": [0]}, {"picked": [1]}])

    assert said.startswith("its terminal doesn't show 'Which color?'")
    assert terminal.pressed == []


def test_a_partly_answered_dialog_gets_no_keys(asking, monkeypatch):
    terminal = _Terminal(asking, [_dialog(COLOR), _dialog(PETS, checked=(0,))], ["1"])
    _front_end(monkeypatch, terminal)

    said = _answer(CHANNEL, "toolu_1", [{"picked": [0]}, {"picked": [0, 1]}])

    assert "'Which pets?' is partly answered in its terminal" in said
    assert said.endswith("after 1 of 3 steps")
    assert [p.keys for p in terminal.pressed] == ["1"]


def test_a_second_answer_while_one_is_typed_is_refused(asking, monkeypatch):
    terminal = _Terminal(asking, [_dialog(COLOR)], [])
    _front_end(monkeypatch, terminal)
    questions._typing.add(CHANNEL)
    try:
        said = _answer(CHANNEL, "toolu_1", [{"picked": [0]}, {"picked": [0]}])
    finally:
        questions._typing.discard(CHANNEL)

    assert said == questions.BUSY
    assert terminal.pressed == []


def test_another_question_after_the_digit_for_typed_text_gets_no_text(asking, monkeypatch):
    terminal = _Terminal(asking, [_dialog(COLOR), _dialog(PETS)], ["3", "-"])
    _front_end(monkeypatch, terminal)

    said = _answer(CHANNEL, "toolu_1", [{"other": "teal"}, {"picked": [0]}])

    assert said.startswith("its terminal doesn't show 'Which color?'")
    assert [p.keys for p in terminal.pressed] == ["3"]


def test_keys_claude_never_records_or_refuses_are_reported_not_as_answered(asking, monkeypatch):
    refused = json.loads(json.dumps(ANSWERED))
    refused["message"]["content"][0]["is_error"] = True
    for recorded, expected in (
        ({"type": "user"}, "hasn't recorded taking them"),
        (refused, "refused"),
    ):
        asking.write_text(asking.read_text().splitlines()[0] + "\n")
        screens = [_dialog(COLOR), _dialog(PETS), SUBMIT]
        _front_end(monkeypatch, _Terminal(asking, screens, ["2", "Enter", "Enter"], recorded))

        said = _answer(CHANNEL, "toolu_1", [{"picked": [1]}, {"picked": [0]}])

        assert expected in said
        assert not _row().is_read


def test_a_report_newer_than_the_question_stays_unread(asking, monkeypatch):
    terminal = _Terminal(asking, [_dialog(COLOR), _dialog(PETS), SUBMIT], ["2", "Enter", "Enter"])
    terminal.on_press = lambda: len(terminal.pressed) == 7 and _report("permission_prompt")
    _front_end(monkeypatch, terminal)

    assert _answer(CHANNEL, "toolu_1", [{"picked": [1]}, {"picked": [0]}]) == ""
    assert _row().is_unread


def test_an_answer_to_another_question_or_that_doesnt_fit_is_refused(asking, monkeypatch):
    terminal = _Terminal(asking, [_dialog(COLOR)], [])
    _front_end(monkeypatch, terminal)

    assert _answer(CHANNEL, "toolu_0", [{"picked": [0]}, {"picked": [0]}]) == (
        "it isn't waiting on that question any more"
    )
    assert "takes one answer" in _answer(CHANNEL, "toolu_1", [{}, {"picked": [0]}])
    assert _answer(CHANNEL, "toolu_1", ["nonsense"]) == "those answers can't be read"
    assert terminal.pressed == []


def test_another_harness_is_answered_through_its_own_asker(monkeypatch):
    with db.connect() as conn:
        db.add(
            conn,
            channel="other:abc",
            message="Permission needed",
            name="worker",
            metadata={"notification_type": "permission_prompt"},
            switch_source="tmux",
        )
        row = db.get_by_channel(conn, "other:abc", unread_only=False)
    assert row is not None
    terminal = _Terminal(None, ["Go on? (y/n)"], [])
    _front_end(monkeypatch, terminal)
    go_on = Question("Go on?", "", (("Yes", ""), ("No", "")), False)

    def plan(asked, answers: list[Answer]) -> list[Step]:
        return [Step(go_on, (interface.Press("yn"[answers[0].picked[0]]),))]

    asker = Asker(
        name="Other",
        pending=lambda row: Asked("q1", (go_on,)),
        result=lambda row, asked_id: False,
        plan=plan,
        ready=lambda screen, question: "" if go_on.text in screen else "not shown",
        still=lambda screen, question: "",
    )

    shown = questions.shown(row, asker)
    assert shown is not None and shown["questions"][0]["text"] == "Go on?"
    assert "Other recorded them as refused" in questions.answer(
        "other:abc", asker, "q1", [{"picked": [1]}]
    )
    assert [p.keys for p in terminal.pressed] == ["n"]
    assert questions.shown(row, askers.of("other:abc")) is None
