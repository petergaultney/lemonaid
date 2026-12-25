"""The answer to a browser that asks for a file a lemon sent its user."""

from ..log import get_logger
from . import attachment_serving, lemon, sent_by_lemon

_log = get_logger("stand.lemon_file_serving")


def get(path: str) -> attachment_serving.Answer | None:
    """*path* is the request's, without its leading slash. None for anything but a file the
    lemon's conversation records as sent, under its own name."""
    if (wanted := sent_by_lemon.asked(path)) is None:
        return None

    channel, call, position, name = wanted
    found = sent_by_lemon.found(lemon.entries(channel), call, position, name)
    if found is None:
        return None

    try:
        return attachment_serving.of_file(found, sent_by_lemon.MAX_BYTES)
    except OSError as error:
        _log.warning("couldn't read %s, which a lemon sent: %s", found, error)
        return None
