import pytest

from lemonaid.front_end.tmux.bootstrap import ready


def test_nothing_is_wrong_when_all_three_are_installed_and_claude_is_signed_in() -> None:
    assert list(ready.problems(lambda name: f"/bin/{name}", lambda: True)) == []


def test_each_missing_program_is_named() -> None:
    found = "\n".join(ready.problems(lambda name: None, lambda: True))

    assert "brew install tmux" in found
    assert "lemonaid is not on your PATH" in found
    assert "Claude Code is not installed" in found


def test_a_signed_out_claude_is_a_problem() -> None:
    assert [p for p in ready.problems(lambda name: name, lambda: False) if "not signed in" in p]


@pytest.mark.parametrize(
    "printed, version",
    [("tmux 3.6a", (3, 6)), ("tmux next-3.7", (3, 7)), ("tmux master", (99, 0))],
)
def test_tmux_version(printed: str, version: tuple[int, int]) -> None:
    assert ready.tmux_version(printed) == version
