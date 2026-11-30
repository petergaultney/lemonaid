"""pith keeps its own copy of lemonaid's signature rules, since it imports nothing from
lemonaid; this test, which may read both, holds the copies together."""

import pytest

from lemonaid.watch import signature as lemonaids
from pith import signature as piths


def test_the_roles_are_the_same() -> None:
    assert piths.ROLE_NAMES == lemonaids.ROLE_NAMES


@pytest.mark.parametrize(
    "names",
    [
        ["SleepRib (Author)"],
        ["Sleep Rib (Reviewer)"],
        ["Author (SleepRib)"],
        ["caleb.gregory", "Caleb Gregory"],
        ["Hilly Had (Lead)", "FilmyBoy (Parent)"],
    ],
)
def test_the_spellings_are_the_same(names: list[str]) -> None:
    assert piths.forms(names) == lemonaids.forms(names)
    assert [piths.parse(n) for n in names] == [lemonaids.parse(n) for n in names]
