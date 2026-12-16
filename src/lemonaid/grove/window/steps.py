"""When each step of a task was reached, logged only for a task that was slow."""

import contextlib
import logging
import time
from collections import abc

SLOW_SECONDS = 0.5


@contextlib.contextmanager
def timed(
    log: logging.Logger, task: str, slow: float = SLOW_SECONDS
) -> abc.Iterator[abc.Callable[[str], None]]:
    """Gives a function that records the step just finished, which any thread may call."""
    began, reached = time.monotonic(), []
    try:
        yield lambda step: reached.append((step, time.monotonic() - began))
    finally:
        took = time.monotonic() - began
        if took >= slow:
            log.info(
                "slow %s: %.2fs (%s)",
                task,
                took,
                ", ".join(f"{step} at {at:.2f}s" for step, at in reached),
            )
