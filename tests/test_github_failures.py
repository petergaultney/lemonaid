from lemonaid.watch import github_failures

# Readings when an outage begins: the wall clock, and the monotonic clock, which stops
# while the computer sleeps.
WALL, AWAKE = 1_765_000_000.0, 5_000.0
HOUR = 3600.0


def _begin() -> dict:
    outage, due = github_failures._assess({"id": "a"}, WALL, AWAKE, 600)
    assert not due
    return outage


def test_an_outage_is_reported_after_the_debounce_of_awake_time():
    outage = _begin()
    assert github_failures._assess(outage, WALL + 599, AWAKE + 599, 600) == (outage, False)
    assert github_failures._report_in(outage, AWAKE + 200, 600) == 400

    reported, due = github_failures._assess(outage, WALL + 600, AWAKE + 600, 600)
    assert due and reported == {**outage, "claimed": WALL + 600}


def test_a_debounce_of_zero_reports_the_first_failure():
    assert github_failures._assess({"id": "a"}, WALL, AWAKE, 0)[1]


def test_a_sleep_starts_the_outage_over():
    woke_wall, woke_awake = WALL + HOUR + 5, AWAKE + 5
    outage, due = github_failures._assess(_begin(), woke_wall, woke_awake, 600)
    assert not due
    assert outage == {"id": "a", "since": woke_wall, "awake_since": woke_awake}

    assert github_failures._assess(outage, woke_wall + 600, woke_awake + 600, 600)[1]


def test_failures_in_brief_wakes_all_night_are_never_reported():
    outage, wall, awake = _begin(), WALL, AWAKE
    for _ in range(100):  # 1,100 awake seconds in all, 11 at a time, 10 minutes apart
        wall, awake = wall + 600, awake + 11
        outage, due = github_failures._assess(outage, wall, awake, 600)
        assert not due


def test_a_sleep_within_the_tolerance_neither_restarts_nor_counts():
    outage = _begin()
    slept = github_failures._SLEEP_TOLERANCE
    assert not github_failures._assess(outage, WALL + 599 + slept, AWAKE + 599, 600)[1]
    assert github_failures._assess(outage, WALL + 600 + slept, AWAKE + 600, 600)[1]

    restarted, due = github_failures._assess(outage, WALL + 601 + slept, AWAKE + 600, 600)
    assert not due and restarted["awake_since"] == AWAKE + 600


def test_a_reported_outage_is_not_reported_again_after_a_sleep():
    outage = {"id": "a", "since": WALL, "awake_since": AWAKE, "delivered": True}
    after = github_failures._assess(outage, WALL + HOUR + 600, AWAKE + 600, 600)
    assert after == (outage, False)
    assert github_failures._report_in(outage, AWAKE + 600, 600) is None


def test_an_outage_an_older_lemonaid_recorded_starts_over():
    outage = {"id": "a", "since": WALL, "claimed": WALL}
    restarted, due = github_failures._assess(outage, WALL + 700, AWAKE, 600)
    assert not due
    assert restarted == {**outage, "since": WALL + 700, "awake_since": AWAKE}


def test_an_outage_from_before_a_restart_starts_over():
    # The monotonic clock restarts with the computer, below or above the saved reading.
    for saved_awake, awake in ((AWAKE + 1000, AWAKE), (50.0, 400.0)):
        outage = {"id": "a", "since": WALL, "awake_since": saved_awake}
        restarted, due = github_failures._assess(outage, WALL + 2 * HOUR, awake, 600)
        assert not due
        assert restarted == {"id": "a", "since": WALL + 2 * HOUR, "awake_since": awake}
