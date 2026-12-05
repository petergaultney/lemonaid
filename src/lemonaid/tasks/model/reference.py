"""How a message to a lemon refers to a task, so the reader knows what it is about."""

import typing as ty


def of(task: ty.Mapping[str, ty.Any]) -> str:
    """`task:<id> (<title>; brief <id>)`; the brief is the one the task belongs to."""
    title = " ".join(str(task["description"]).split())
    brief = f"; brief {task['spec_brief_id']}" if task["spec_brief_id"] else ""
    return f"task:{task['task_id']} ({title}{brief})"
