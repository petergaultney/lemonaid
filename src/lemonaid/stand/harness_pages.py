"""Which harness's lemons a page can show."""

from . import claude_page, codex_page, openclaw_page
from .harness_page import HarnessPage, unknown

_ALL = {each.name: each for each in (claude_page.PAGE, codex_page.PAGE, openclaw_page.PAGE)}


def of(channel: str) -> HarnessPage:
    harness = channel.partition(":")[0]
    return _ALL.get(harness) or unknown(harness)
