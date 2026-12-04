from lemonaid.grove.source import digits

DAY = 86400.0
NOW = 1_800_000_000.0


def _digits(records: digits.Records) -> dict[str, int]:
    return {name: record["digit"] for name, record in records.items()}


def test_new_groups_take_the_lowest_free_digits_in_the_inbox_order():
    assert _digits(digits.assign({}, ["a", "b", "c"], NOW, 0)) == {"a": 1, "b": 2, "c": 3}
    assert _digits(digits.assign({}, ["a", "b"], NOW, 1)) == {"a": 2, "b": 3}


def test_a_group_keeps_its_digit_when_an_earlier_group_empties():
    first = digits.assign({}, ["a", "b", "c"], NOW, 0)
    assert _digits(digits.assign(first, ["b", "c"], NOW + DAY, 0)) == {"a": 1, "b": 2, "c": 3}


def test_a_group_with_no_live_lemons_holds_its_digit_for_five_days_then_frees_it():
    first = digits.assign({}, ["a", "b"], NOW, 0)
    held = digits.assign(first, ["b"], NOW + 4 * DAY, 0)
    assert _digits(digits.assign(held, ["b", "c"], NOW + 4 * DAY, 0)) == {"a": 1, "b": 2, "c": 3}
    assert _digits(digits.assign(held, ["b", "c"], NOW + 6 * DAY, 0)) == {"b": 2, "c": 1}


def test_a_group_that_returns_within_the_hold_has_its_digit_back():
    first = digits.assign({}, ["a", "b"], NOW, 0)
    held = digits.assign(first, ["b"], NOW + DAY, 0)
    assert _digits(digits.assign(held, ["a", "b"], NOW + 2 * DAY, 0)) == {"a": 1, "b": 2}


def test_unreadable_records_are_assigned_afresh():
    saved = {"a": {"digit": "x", "live": NOW}, "b": {"digit": 0, "live": NOW}}
    assert _digits(digits.assign(saved, ["a", "b"], NOW, 0)) == {"a": 1, "b": 2}


def test_the_live_time_is_refreshed_at_most_once_a_day():
    saved = {"a": {"digit": 1, "live": NOW}}
    assert digits.assign(saved, ["a"], NOW + 3600, 0) == saved
    assert digits.assign(saved, ["a"], NOW + 2 * DAY, 0)["a"]["live"] == NOW + 2 * DAY


def test_a_group_shifted_onto_a_live_group_trades_with_it():
    records = digits.assign({}, ["a", "b"], NOW, 0)
    assert _digits(digits.shifted(records, {"a", "b"}, "b", 1)) == {"a": 2, "b": 1}


def test_a_group_shifted_onto_a_resting_groups_digit_takes_it_and_that_group_forgets_it():
    records = digits.assign(digits.assign({}, ["a", "b"], NOW, 0), ["b"], NOW, 0)
    assert _digits(digits.shifted(records, {"b"}, "b", 1)) == {"b": 1}


def test_a_group_shifted_to_a_free_digit_takes_it():
    records = digits.assign({}, ["a"], NOW, 0)
    assert _digits(digits.shifted(records, {"a"}, "a", 3)) == {"a": 3}


def test_the_hold_can_be_set():
    first = digits.assign({}, ["a", "b"], NOW, 0)
    held = digits.assign(first, ["b"], NOW + DAY, 0, hold=2 * DAY)
    assert _digits(digits.assign(held, ["b", "c"], NOW + 2 * DAY, 0, hold=2 * DAY)) == {
        "a": 1,
        "b": 2,
        "c": 3,
    }
    assert _digits(digits.assign(held, ["b", "c"], NOW + 3 * DAY, 0, hold=2 * DAY)) == {
        "b": 2,
        "c": 1,
    }
