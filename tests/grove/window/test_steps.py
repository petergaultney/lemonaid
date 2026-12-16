import logging

from lemonaid.grove.window import steps


def test_only_a_slow_task_is_logged_with_when_each_step_was_reached(caplog):
    log = logging.getLogger("steps-test")
    with caplog.at_level(logging.INFO, "steps-test"):
        with steps.timed(log, "jump to claude:1", slow=60) as step:
            step("pane checked")
        assert not caplog.messages

        with steps.timed(log, "jump to claude:1", slow=0) as step:
            step("pane checked")
            step("client switched")
    assert len(caplog.messages) == 1
    line = caplog.messages[0]
    assert line.startswith("slow jump to claude:1: ")
    assert line.index("pane checked at 0.0") < line.index("client switched at 0.0")
