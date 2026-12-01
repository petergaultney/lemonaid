from lemonaid.harness.openclaw import sessions

KEY = "agent:garden:dashboard:5a1d"
NOW_MS = 1_796_090_466_000
TURN_ENDED_MS = NOW_MS - 600_000


def session(interacted_ms: int, status: str = "done") -> sessions.Session:
    return sessions.Session(
        KEY, "sid-1", "garden", "direct", status, interacted_ms, 188_890, 258_400, interacted_ms
    )
