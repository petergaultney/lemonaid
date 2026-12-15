"""Bringing an archived OpenClaw session back, as the gateway's `sessions.patch` does it."""

from . import gateway

_TIMEOUT_SECONDS = 60


def is_archived_refusal(error: gateway.Refused) -> bool:
    return "is archived" in str(error)


def restore(executable: str, session_key: str) -> None:
    """Un-archive *session_key*. Raises OSError if the gateway can't, or doesn't list it as archived.

    The patch must name the session's current id and lifecycle revision, so it reads them from the
    archived list first.
    """
    listed = gateway.call(
        executable, "sessions.list", {"archived": True, "limit": 1_000_000}, _TIMEOUT_SECONDS
    )
    found = next(
        (each for each in listed.get("sessions") or [] if each.get("key") == session_key), None
    )
    if found is None:
        raise OSError(f"{session_key} is not among the archived sessions")

    gateway.call(
        executable,
        "sessions.patch",
        {
            "key": session_key,
            "archived": False,
            "expectedSessionId": found.get("sessionId"),
            "expectedLifecycleRevision": found.get("lifecycleRevision"),
        },
        _TIMEOUT_SECONDS,
    )
