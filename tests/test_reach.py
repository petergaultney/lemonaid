from lemonaid.front_end import interface, reach
from lemonaid.harness import resumable
from lemonaid.inbox import db, unreachable


def _row(channel: str, **metadata) -> db.Notification:
    return db.Notification(id=1, channel=channel, message="", metadata=metadata)


def _front_end(answer: str) -> interface.FrontEnd:
    return interface.FrontEnd(None, None, None, None, reach=lambda row: answer)  # type: ignore[arg-type]


def test_a_front_end_that_can_tell_answers_for_its_lemons():
    row = _row("claude:abc", unreachable="its harness said so")

    assert reach.why_not(row, _front_end("pane is busy")) == "pane is busy"


def test_a_front_end_that_cannot_tell_falls_back_on_the_reason_the_harness_recorded():
    row = _row("claude:abc", unreachable="its harness said so")

    assert reach.why_not(row, None) == unreachable.reason(row) == "its harness said so"


def test_a_lemon_nothing_recorded_a_reason_for_is_reachable():
    assert reach.why_not(_row("claude:abc"), None) == ""


def test_a_conversation_the_harness_reports_unreachable_is_not_resumable():
    assert not resumable.of(_row("claude:abc", unreachable="gone"))
    assert not resumable.of(_row("openclaw:agent:garden:main", unreachable="gone"))
    assert resumable.of(_row("openclaw:agent:garden:main"))
