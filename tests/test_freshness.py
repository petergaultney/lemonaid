from lemonaid import freshness


def test_an_unread_lemon_is_halfway_to_deep_sea_after_one_half_life():
    assert freshness.color(0, True, 3600) == freshness.RAMP[0]
    assert freshness.color(3600, True, 3600) == freshness.RAMP[2]
    assert freshness.color(1800, True, 3600) == freshness.color(3600, True, 7200)


def test_an_old_unread_lemon_stays_one_step_short_of_a_read_one():
    old = freshness.color(100 * 3600, True, 3600)
    assert old != freshness.RAMP[-1]
    assert old == freshness.color(10 * 3600, True, 3600)


def test_a_read_lemon_is_deep_sea_at_once():
    assert freshness.color(0, False) == freshness.RAMP[-1]


def test_ink_is_dark_on_lime_and_light_on_deep_sea():
    assert freshness.ink(freshness.RAMP[0]) != freshness.ink(freshness.RAMP[-1])
