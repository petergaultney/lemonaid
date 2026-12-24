"""A chat message that starts with `t:`, saved as a thread in the lemon's brief.

The message itself reaches the lemon as typed. The UserPromptSubmit hook adds a note that says
where it was saved. Messages from lemonaid and from other lemons open with a header of their own,
so they never count.
"""

import re

from ..log import get_logger
from ..messages import user_threads
from . import session_brief

_log = get_logger("hooks.chat_threads")

_THREAD = re.compile(r"\s*t:\s+(?P<said>\S.*)", re.IGNORECASE | re.DOTALL)


def note(data: dict, harness: str) -> str:
    """Save the prompt a UserPromptSubmit hook reports, if it asks for that, and what to tell the
    lemon; "" for any other prompt."""
    asked = _THREAD.fullmatch(str(data.get("prompt") or ""))
    if data.get("hook_event_name") != "UserPromptSubmit" or data.get("agent_id") or not asked:
        return ""

    path = session_brief.attached(data, harness)
    number, problem = (
        user_threads.added(path, asked["said"].strip()) if path else (0, "you have no brief")
    )
    if problem:
        _log.warning("did not save a chat message as a thread: %s", problem)
        return (
            "Your user started this message with `t:`, to save it as a thread in your brief, but"
            f" lemonaid couldn't: {problem}. Tell them so, and answer in chat."
        )

    return (
        f"lemonaid saved this message in your brief as T{number}. {user_threads.how(number)}"
        " In chat, give only the short version."
    )
