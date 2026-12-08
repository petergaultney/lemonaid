from lemonaid.harness.codex import steering

from .shared import THREAD, TURN, daemon, error, hang_up, result, turn, turns


def test_a_running_turn_is_steered_with_the_client_id_and_its_own_turn_id():
    answers = {
        "thread/turns/list": turns(turn(TURN, "inProgress")),
        "turn/steer": result({"turnId": TURN}),
    }
    with daemon(answers) as (address, seen):
        running = steering.running_turn(address, THREAD)
        outcome = steering.steer(address, THREAD, running, "Memory is low.", "lemonaid-abc")

    [request] = [each for each in seen if each.get("method") == "turn/steer"]
    assert (running, outcome) == (TURN, steering.Steer.STEERED)
    assert request["params"]["expectedTurnId"] == TURN
    assert request["params"]["clientUserMessageId"] == "lemonaid-abc"
    assert request["params"]["input"][0]["text"] == "Memory is low."


def test_an_idle_thread_has_no_running_turn():
    with daemon({"thread/turns/list": turns(turn(TURN, "completed"))}) as (address, _):
        assert steering.running_turn(address, THREAD) == ""


def test_a_refused_steer_was_not_sent():
    answers = {"turn/steer": error("expected active turn id `turn-2` but found `turn-3`")}
    with daemon(answers) as (address, _):
        outcome = steering.steer(address, THREAD, TURN, "text", "lemonaid-abc")

    assert outcome is steering.Steer.NOT_SENT


def test_a_steer_the_daemon_hangs_up_on_is_unsure():
    with daemon({"turn/steer": hang_up}) as (address, _):
        outcome = steering.steer(address, THREAD, TURN, "text", "lemonaid-abc")

    assert outcome is steering.Steer.UNSURE


def test_a_daemon_hanging_up_on_the_turn_check_has_no_running_turn():
    with daemon({"thread/turns/list": hang_up}) as (address, _):
        assert steering.running_turn(address, THREAD) == ""


def test_no_daemon_is_started_to_steer(tmp_path, monkeypatch):
    monkeypatch.setattr(
        steering.daemon, "_start", lambda: (_ for _ in ()).throw(AssertionError("started"))
    )

    where = f"unix://{tmp_path}/none.sock"

    assert steering.running_turn(where, THREAD) == ""
    assert steering.steer(where, THREAD, TURN, "text", "lemonaid-abc") is steering.Steer.NOT_SENT
