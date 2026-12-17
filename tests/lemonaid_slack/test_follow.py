import pytest

from lemonaid_slack import follow

from .shared import CHANNEL, LINK


def test_a_filter_watch_reads_a_channel_and_has_a_target_of_its_own():
    plain = follow.parse([CHANNEL.link])
    eyes = follow.parse([CHANNEL.link, "--filter", "eyes", "--event", "reaction_added"])
    deploys = follow.parse([CHANNEL.link, "--filter", "deploys"])

    assert eyes.kinds == ("reaction_added",) and deploys.kinds == ("message", "reply")
    assert len({plain.target, eyes.target, deploys.target}) == 3
    assert eyes.target[:2] == (CHANNEL.channel, "filter")


@pytest.mark.parametrize(
    "args",
    [
        [CHANNEL.link, "--event", "reaction_added"],
        [LINK, "--filter", "eyes"],
        [CHANNEL.link, "--filter", "eyes", "--match", "x"],
        [CHANNEL.link, "--filter", "eyes", "--event", "typing"],
    ],
)
def test_what_a_filter_cannot_combine_with_is_a_usage_error(args):
    with pytest.raises(follow.Usage):
        follow.parse(args)


def test_a_filter_names_its_cursor_with_a_digest_of_its_path():
    targets = [
        follow.parse([CHANNEL.link, "--filter", name]).target
        for name in ("ada/eyes.py", "/etc/../../x", "../../outside", "eyes.py")
    ]

    for target in targets:
        assert not any("/" in word or word in ("..", ".") for word in target)
        assert len(target[-1]) == 16
    assert len(set(targets)) == len(targets)
