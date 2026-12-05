import logging
import time
from collections import abc

import pytest

from lemonaid.rules import commands, patterns
from tests.rules import shared


def _patterns(tmp_path, *fields: dict) -> list[patterns.Pattern]:
    return patterns.load(shared.write(tmp_path, *fields)).patterns


def _logged(caplog, call: abc.Callable[[], object]) -> tuple[object, list[str], float]:
    """What *call* returned, the lines it logged, and the seconds it took."""
    logging.getLogger("lemonaid").addHandler(caplog.handler)
    started = time.monotonic()
    try:
        returned = call()
    finally:
        logging.getLogger("lemonaid").removeHandler(caplog.handler)
    return returned, [record.getMessage() for record in caplog.records], time.monotonic() - started


def test_a_pattern_opens_once_one_command_matches_its_after_command(tmp_path):
    found = _patterns(tmp_path, shared.AFTER_PUSH)
    deadline = time.monotonic() + 5

    assert commands.opened(found, ["git status", "git push -u origin topic"], 0.5, deadline) == {
        "merge-ask"
    }
    assert commands.opened(found, ["git status", "git pushd"], 0.5, deadline) == set()
    assert commands.opened(found, iter(()), 0.5, deadline) == set()


def test_a_pattern_whose_after_command_runs_out_of_time_stays_closed(tmp_path, caplog):
    slow = _patterns(tmp_path, {**shared.AFTER_PUSH, "after_command": r"(a|aa)+$"})

    opened, logged, _ = _logged(
        caplog, lambda: commands.opened(slow, ["a" * 10000 + "!"], 0.05, time.monotonic() + 5)
    )

    assert opened == set()
    assert logged == ["merge-ask stays closed: its after_command ran out of time"]


def test_reading_the_commands_stops_at_the_deadline(tmp_path, caplog):
    def slow_transcript() -> abc.Iterator[str]:
        yield "git push"
        time.sleep(2)

    found = _patterns(tmp_path, shared.AFTER_PUSH)

    opened, logged, took = _logged(
        caplog, lambda: commands.opened(found, slow_transcript(), 0.5, time.monotonic() + 0.05)
    )

    assert opened == set()
    assert took < 0.5
    assert logged == ["out of time reading the session's commands, so merge-ask stay closed"]


@pytest.mark.parametrize("left", [0.1, 0])
def test_every_search_together_stops_at_the_deadline(tmp_path, caplog, left):
    slow = [
        {**shared.REVIEWER_ASK, "id": f"slow-{number}", "after_command": r"(a|aa)+$"}
        for number in range(4)
    ]
    found = _patterns(tmp_path, *slow)

    opened, logged, took = _logged(
        caplog,
        lambda: commands.opened(found, ["a" * 10000 + "!"], 0.5, time.monotonic() + left),
    )

    assert opened == set()
    assert took < 0.4
    assert len(logged) == (4 if left else 1)
