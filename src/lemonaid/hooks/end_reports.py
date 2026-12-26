"""Whether a harness reports a quit to lemonaid, so that one ending without a report crashed.

Anything that can't be read counts as not reporting, so a stop is archived as before.
"""

from . import harnesses


def reported(harness: str, cwd: str) -> bool:
    """Whether *harness*, run in *cwd*, tells lemonaid when someone quits it."""
    found = harnesses.named(harness)
    return found is not None and found.quits_reported(cwd)
