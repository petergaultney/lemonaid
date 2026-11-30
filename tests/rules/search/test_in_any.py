import time

import pytest

from lemonaid.rules import search


def test_any_text_matching_is_enough():
    assert search.in_any(r"\bgit push\b", ["git status", "git push"], 0.5)
    assert not search.in_any(r"\bgit push\b", ["git status", "git pushd"], 0.5)


def test_the_limit_covers_every_text_together():
    started = time.monotonic()

    with pytest.raises(search.TooSlow):
        search.in_any(r"(a|aa)+$", ["b", "a" * 10000 + "!"], 0.05)

    assert time.monotonic() - started < 1
