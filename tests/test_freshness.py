from lemonaid import freshness


def test_a_lemon_is_halfway_to_deep_sea_after_one_half_life():
    assert freshness.color(0, 3600) == freshness.RAMP[0]
    assert freshness.color(3600, 3600) == freshness.RAMP[2]
    assert freshness.color(1800, 3600) == freshness.color(3600, 7200)


def test_an_old_lemon_settles_on_deep_sea():
    assert freshness.color(100 * 3600, 3600) == freshness.RAMP[-1]


def test_ink_is_dark_on_lime_and_light_on_deep_sea():
    assert freshness.ink(freshness.RAMP[0]) != freshness.ink(freshness.RAMP[-1])


def test_legible_leaves_a_light_color_alone_and_lifts_deep_sea():
    assert freshness.legible(freshness.RAMP[0]) == freshness.RAMP[0]
    lifted = freshness.legible(freshness.RAMP[-1])
    assert lifted != freshness.RAMP[-1]
    assert freshness._luma(lifted) >= freshness._MIN_TEXT_LUMA - 1


def test_legible_darkens_lime_for_a_light_background():
    darkened = freshness.legible(freshness.RAMP[0], light=True)
    assert freshness._luma(darkened) <= freshness._MAX_TEXT_LUMA + 1
    assert freshness.legible(freshness.RAMP[-1], light=True) == freshness.RAMP[-1]
