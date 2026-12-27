"""How each harness's sessions are resumed by command line."""

from .claude import resume_line as claude
from .codex import resume_line as codex
from .resume_line import ResumeLine

_ALL = {
    each.name: each
    for each in (
        claude.RESUME,
        codex.RESUME,
        ResumeLine("openclaw", "openclaw --session {session_key}"),
        ResumeLine("opencode", "opencode --session {session_id}"),
    )
}


def of(channel: str) -> ResumeLine:
    name = channel.partition(":")[0]
    return _ALL.get(name, ResumeLine(name))
