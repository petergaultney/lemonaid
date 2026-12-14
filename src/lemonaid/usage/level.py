"""How heavily a 7-day window is being used, judged against the week before it as well as its own
hours so far.

A typical week says what share of a week's usage falls in each hour, so usage so far divided by
the share elapsed is the window's level. Early on, and over a quiet weekend especially, that share
is small, and an unusually busy or idle start would set the level for the whole window. So the
week before the window counts as if `_PRIOR_SHARE` of a typical week had already been seen at its
level. The weight came from backtesting projections of whole windows against past usage.

The hourly usage is cached and rebuilt about once a day, so it can end hours before the window's
live used percent was read. The hours between are assumed to have run at the blended level, which
also sets how usage converts to percent; a level taken from the cache alone and applied to the
live rate swings wildly after a quiet or busy stretch the cache hasn't caught up with.
"""

from . import weekly

WEEK_S = 7 * 86400
_PRIOR_SHARE = 0.3


def factor(curve: weekly.Curve, start: float, through: float, now: float) -> float:
    """What to multiply the level the window's used percent shows by: under 1 when it runs hotter
    than the week before, over 1 when cooler, and 1 when the window or the week before has no
    usage to compare.

    `curve.hourly` must hold all usage before `through`, which is clamped to the window so far;
    an hour that `through` falls inside counts with the share of the curve before it.
    """
    through = min(max(through, start), now)
    seen = sum(v for h, v in curve.hourly.items() if start <= h < through)
    before = sum(v for h, v in curve.hourly.items() if start - WEEK_S <= h < start)
    seen_share = weekly.share(curve.weights, start, through, curve.tz)
    share = weekly.share(curve.weights, start, now, curve.tz)
    if seen <= 0 or before <= 0 or share <= 0:
        return 1.0

    blended = (seen + _PRIOR_SHARE * before) / (seen_share + _PRIOR_SHARE)
    so_far = seen + (share - seen_share) * blended

    return share * blended / so_far
