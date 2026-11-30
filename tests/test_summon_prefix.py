import subprocess
from unittest import mock

import pytest

from lemonaid.front_end.tmux import summon_prefix


def _shown(stdout: str):
    return mock.patch.object(summon_prefix.command, "run", return_value=mock.Mock(stdout=stdout))


@pytest.mark.parametrize(
    ("shown", "key"), [("`\n", "`"), ("a\n", "a"), ("C-b\n", ""), ("\n", ""), ("M-a\n", "")]
)
def test_only_a_single_character_prefix_is_followed(shown, key):
    with _shown(shown):
        assert summon_prefix.prefix_key() == key


@pytest.mark.parametrize("error", [FileNotFoundError(), subprocess.TimeoutExpired("tmux", 2)])
def test_no_tmux_means_no_prefix(error):
    with mock.patch.object(summon_prefix.command, "run", side_effect=error):
        assert summon_prefix.prefix_key() == ""
