from lemonaid.harness.openclaw import dropped

from .shared import KEY, NOW_MS, TURN_ENDED_MS, session


def test_a_message_after_the_last_turn_that_started_none_is_suspect():
    found = {KEY: session(NOW_MS - 120_000)}

    assert dropped.find(found, {KEY: TURN_ENDED_MS}, NOW_MS) == [
        dropped.Dropped(KEY, NOW_MS - 120_000)
    ]


def test_a_message_during_a_turn_joins_it():
    found = {KEY: session(TURN_ENDED_MS - 30_000)}

    assert dropped.find(found, {KEY: TURN_ENDED_MS}, NOW_MS) == []


def test_a_message_gets_time_to_start_its_turn():
    found = {KEY: session(NOW_MS - 30_000)}

    assert dropped.find(found, {KEY: TURN_ENDED_MS}, NOW_MS) == []


def test_a_running_session_drops_nothing():
    found = {KEY: session(NOW_MS - 120_000, status="running")}

    assert dropped.find(found, {KEY: TURN_ENDED_MS}, NOW_MS) == []


def test_only_lemons_are_checked():
    found = {KEY: session(NOW_MS - 120_000)}

    assert dropped.find(found, {}, NOW_MS) == []
