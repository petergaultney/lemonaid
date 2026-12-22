"""A question a lemon waits on, shown on its page and answered from there through its front end.

What a question looks like is its harness's to say, through an `Asker`. Before every key, the
terminal must show the question the key answers (unanswered, before that question's first key)
and the harness must still wait on the one the page showed. A key can still land after the
screen changes between that check and the key, which tmux gives no way to rule out.
"""

import threading
import time
from collections import abc

from ..front_end import interface, location, pick
from ..harness.questions import Answer, Asked, Asker, Step
from ..inbox import db

_POLL_SECONDS = 0.1
_TRIES = 30  # of _POLL_SECONDS, for the dialog to draw the next question
_TYPED_PAUSE_SECONDS = 0.3  # after typed text, so a key after it isn't read with it as a paste
_REDRAW_TRIES = 5  # of _POLL_SECONDS, for the screen to show a key
_RECORDED_TRIES = 100  # of _POLL_SECONDS, for the harness to record the answer
CANT = "lemonaid can't answer in this lemon's terminal; answer it there"
BUSY = "another answer to this lemon is being typed"

_typing: set[str] = set()  # channels an answer is being typed into
_typing_lock = threading.Lock()


def _asked(row: db.Notification, asker: Asker) -> Asked | None:
    """The harness's record says whether a question is still pending, so a row read before its
    turn was recorded still shows it. A newer report, a turn recorded after the question, or a
    snoozed or archived row doesn't."""
    if not row.reported_asking:
        return None

    if row.is_snoozed or row.is_archived:
        return None

    if row.turn_at is not None and row.turn_at > row.created_at:
        return None

    return asker.pending(row)


def _answering(end: interface.FrontEnd | None) -> bool:
    return bool(end and end.screen and end.press)


def shown(row: db.Notification, asker: Asker | None) -> dict | None:
    """Text only: the page draws each string as it is, never as HTML."""
    asked = _asked(row, asker) if asker else None
    if asked is None:
        return None

    end = pick.named(location.of(row.metadata, row.switch_source).front_end)
    return {
        "id": asked.id,
        "questions": [
            {
                "text": q.text,
                "header": q.header,
                "options": [{"label": label, "description": about} for label, about in q.options],
                "multi": q.multi,
            }
            for q in asked.questions
        ],
        "answerable": _answering(end),
        "why": "" if _answering(end) else CANT,
    }


def _parsed(raw: abc.Sequence[dict]) -> list[Answer]:
    return [
        Answer(tuple(int(at) for at in each.get("picked") or ()), str(each.get("other") or ""))
        for each in raw
    ]


def _still_asked(row: db.Notification, asker: Asker, asked_id: str) -> bool:
    found = asker.pending(row)
    return found is not None and found.id == asked_id


def _redrawn(
    row: db.Notification, screen: abc.Callable[[db.Notification], str | None], before: str
) -> None:
    """Wait for a key to change the screen, which a key that needs no change may never do."""
    for _ in range(_REDRAW_TRIES):
        if (screen(row) or "") != before:
            return

        time.sleep(_POLL_SECONDS)


def _step(
    row: db.Notification,
    asker: Asker,
    screen: abc.Callable[[db.Notification], str | None],
    press: abc.Callable[[db.Notification, abc.Sequence[interface.Press]], str],
    asked_id: str,
    step: Step,
) -> str:
    """Press *step*'s keys once the dialog shows its question. Returns why it stopped, or ""."""
    why = ""
    for _ in range(_TRIES):
        if step.optional and asker.result(row, asked_id) is not None:
            return ""

        if not (why := asker.ready(screen(row) or "", step.question)):
            break

        time.sleep(_POLL_SECONDS)
    if why:
        return why

    for at, each in enumerate(step.presses):
        if not _still_asked(row, asker, asked_id):
            return "it isn't waiting on that question any more"

        before = screen(row) or ""
        if why := (asker.still if at else asker.ready)(before, step.question):
            return why

        if why := press(row, [each]):
            return why

        if each.text:
            time.sleep(_TYPED_PAUSE_SECONDS)
        else:
            _redrawn(row, screen, before)

    return ""


def _recorded(row: db.Notification, asker: Asker, asked_id: str) -> str:
    """Why the harness doesn't show it took the answer to *asked_id*, or ""."""
    for _ in range(_RECORDED_TRIES):
        took = asker.result(row, asked_id)
        if took is not None:
            return (
                ""
                if took
                else f"lemonaid typed the answers, but {asker.name} recorded them as refused"
            )

        time.sleep(_POLL_SECONDS)
    return (
        f"lemonaid typed the answers, but {asker.name} hasn't recorded taking them;"
        " look at its terminal before answering again"
    )


def _typed(
    row: db.Notification,
    asker: Asker,
    end: interface.FrontEnd,
    asked_id: str,
    raw: abc.Sequence[dict],
) -> str:
    assert end.screen is not None and end.press is not None
    asked = _asked(row, asker)
    if asked is None or asked.id != asked_id:
        return "it isn't waiting on that question any more"

    try:
        steps = asker.plan(asked.questions, _parsed(raw))
    except (TypeError, ValueError, AttributeError):
        return "those answers can't be read"
    if isinstance(steps, str):
        return steps

    for at, step in enumerate(steps):
        if why := _step(row, asker, end.screen, end.press, asked_id, step):
            typed = f" after {at} of {len(steps)} steps" if at else ""
            return f"{why}, so lemonaid stopped typing{typed}"

    if why := _recorded(row, asker, asked_id):
        return why

    with db.connect() as conn:  # a report newer than the question stays unread
        db.mark_read_through(conn, row.channel, row.created_at)
    return ""


def answer(channel: str, asker: Asker | None, asked_id: str, raw: abc.Sequence[dict]) -> str:
    """Give the lemon on *channel* the answers *raw* ({picked, other} for each question) to the
    question *asked_id*. Returns why it couldn't, or ""."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return f"No live lemon on {channel}"

    end = pick.named(location.of(row.metadata, row.switch_source).front_end)
    if asker is None or end is None or end.screen is None or end.press is None:
        return CANT

    with _typing_lock:
        if channel in _typing:
            return BUSY

        _typing.add(channel)
    try:
        return _typed(row, asker, end, asked_id, raw)
    finally:
        with _typing_lock:
            _typing.discard(channel)
