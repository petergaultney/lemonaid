import datetime as dt

UTC = dt.UTC
MONDAY = dt.date(2026, 1, 5)


def epoch(day: dt.date, hour: int = 0) -> int:
    return int(dt.datetime.combine(day, dt.time(hour), UTC).timestamp())


def working_weeks(weeks: int, per_hour: float = 10) -> dict[int, float]:
    """Mon-Fri 09:00-17:00, plus Saturday 10:00-12:00 at half the rate."""
    hours = {}
    for n in range(weeks * 7):
        day = MONDAY + dt.timedelta(days=n)
        if day.weekday() < 5:
            hours.update({epoch(day, h): per_hour for h in range(9, 17)})
        elif day.weekday() == 5:
            hours.update({epoch(day, h): per_hour / 2 for h in range(10, 12)})

    return hours


def today_after(weeks: int) -> dt.date:
    return MONDAY + dt.timedelta(days=weeks * 7)
