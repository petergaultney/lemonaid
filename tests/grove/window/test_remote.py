"""`grove window remote` with several groves: one window each, the next shown in the last's place."""

import dataclasses

import pytest

pytest.importorskip("webview")

from lemonaid.grove.window import remote  # noqa: E402


@dataclasses.dataclass
class _Window:
    x: int = 0
    y: int = 0
    width: int = 1200
    height: int = 800
    hidden: bool = False
    destroyed: int = 0

    def move(self, x: int, y: int) -> None:
        self.x, self.y = x, y

    def resize(self, width: int, height: int) -> None:
        self.width, self.height = width, height

    def show(self) -> None:
        self.hidden = False

    def hide(self) -> None:
        self.hidden = True

    def destroy(self) -> None:
        self.destroyed += 1


def test_the_next_grove_takes_the_shown_ones_place():
    first, second = _Window(x=40, y=50, width=900, height=700), _Window(hidden=True)
    shown = [0]

    assert remote._show([first, second], shown, 1)

    assert (second.x, second.y, second.width, second.height) == (40, 50, 900, 700)
    assert (first.hidden, second.hidden, shown) == (True, False, [1])
    assert not remote._show([first, second], shown, 1)
    assert not remote._show([first], [0], 0)


def test_closing_one_grove_closes_them_all_once():
    windows, closing = [_Window(), _Window(hidden=True)], [False]

    remote._close_all(windows, closing)
    remote._close_all(windows, closing)

    assert [w.destroyed for w in windows] == [1, 1]
