import datetime as dt

from lemonaid.usage import samples, weekly

WINDOW_S = 1000 * 60  # a 1000-minute window; epoch 0 is its start when resets_at == WINDOW_S
MID = WINDOW_S / 2


def sample(used: float, resets_at: float = WINDOW_S) -> samples.Sample:
    return samples.Sample(used, int(resets_at), 1000)


WEEK_S = 7 * 86400
MONDAY = dt.datetime(2026, 1, 5, tzinfo=dt.UTC).timestamp()
QUARTER = MONDAY + WEEK_S / 4  # half of the front-loaded week's usage, a quarter of its time
_FIRST_HALF = tuple([1 / 84] * 84 + [0] * 84)


def front_loaded(used: float) -> samples.Sample:
    """A 7-day window from Monday whose typical week spends all its usage by Thursday noon."""
    return samples.Sample(
        used,
        int(MONDAY + WEEK_S),
        10080,
        weekly.Curve(_FIRST_HALF, (_FIRST_HALF, tuple([1 / 168] * 168)), dt.UTC),
    )
