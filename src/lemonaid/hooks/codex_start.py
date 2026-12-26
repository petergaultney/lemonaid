"""Register a Codex thread as it starts, and name it once its brief is claimed."""

from ..harness.codex import startup, thread_name


def register(data: dict) -> str:
    """So the brief waiting on its window can claim it now."""
    startup.register(data)
    return ""


def push_name(thread: str) -> None:
    thread_name.push(thread)
