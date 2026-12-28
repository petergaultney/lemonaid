"""The channel a connected grove's lemon goes by here, and the page it names."""

from . import connections

_PREFIX = "far:"
_GONE = "gone:"


def channel(grove: str, there: str) -> str:
    return f"{_PREFIX}{grove}:{there}"


def gone_channel(grove: str, kind: str, target: str) -> str:
    """For what was chosen and its grove no longer has, which has no page."""
    return channel(grove, f"{_GONE}{kind}:{target}")


def there(channel: str) -> tuple[str, str]:
    """The grove a channel here is of, and the lemon's channel on it."""
    grove, _, lemon = channel.removeprefix(_PREFIX).partition(":")
    return grove, lemon


def is_far(channel: str) -> bool:
    return channel.startswith(_PREFIX)


def page(channel: str) -> tuple[str, str]:
    """The address of the lemon's page on its own stand, else why it has none."""
    grove, lemon = there(channel)
    connection = next((c for c in connections.listed() if c.id == grove), None)
    if connection is None:
        return "", "that grove is no longer connected"
    if lemon.startswith(_GONE):
        return "", f"{connection.name} no longer has it"
    return connection.lemon_page(lemon), ""
