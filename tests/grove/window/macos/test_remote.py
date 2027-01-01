"""`grove window remote` with several groves: one window each, the next shown in the last's place."""

import dataclasses
import time

import pytest

pytest.importorskip("webview")
pytest.importorskip("PyObjCTools")  # pywebview installs on Linux too; the window needs macOS

from lemonaid.grove.window import home  # noqa: E402
from lemonaid.grove.window.macos import remote  # noqa: E402


@dataclasses.dataclass
class _Window:
    x: int = 0
    y: int = 0
    width: int = 1200
    height: int = 800
    hidden: bool = False
    destroyed: int = 0
    url: str = ""
    loaded: list[str] = dataclasses.field(default_factory=list)
    evaluated: list[str] = dataclasses.field(default_factory=list)

    def evaluate_js(self, script: str) -> None:
        self.evaluated.append(script)

    def get_current_url(self) -> str:
        return self.url

    def load_url(self, url: str) -> None:
        self.loaded.append(url)
        self.url = url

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


def test_the_grove_switched_to_shows_the_whole_grove():
    first, second = _Window(), _Window(hidden=True)

    remote._show([first, second], [0], 1)

    assert second.evaluated == [remote._WHOLE]
    assert (
        'sessionStorage.removeItem("lemonaid-grove-zoomed")' in remote._WHOLE
    )  # also before data arrives
    assert first.evaluated == []


def test_closing_one_grove_closes_them_all_once():
    windows, closing = [_Window(), _Window(hidden=True)], [False]

    remote._close_all(windows, closing)
    remote._close_all(windows, closing)

    assert [w.destroyed for w in windows] == [1, 1]


def test_the_picker_shows_a_grove_with_a_window_here_in_its_own_window():
    bases = ["http://work.local:8770/", "http://home-server:8770/"]
    asked: list[int] = []
    grove_api = remote._GroveApi(bases, lambda: False, asked.append, lambda: None, lambda: None)

    assert [g["name"] for g in grove_api.groves()] == ["work.local:8770", "home-server:8770"]
    assert grove_api.show_grove("http://home-server:8770/")
    assert not grove_api.show_grove("http://third:8770/")
    assert asked == [1]


def test_a_window_the_picker_took_elsewhere_goes_back_to_its_own_grove():
    bases = ["http://work.local:8770/", "http://home-server:8770/"]
    first = _Window(url="http://third:8770/grove")
    second = _Window(hidden=True, url="http://home-server:8770/grove")
    shown = [0]

    remote._show_home([first, second], bases, shown, 0)
    remote._show_home([first, second], bases, shown, 1)
    time.sleep(home.ANSWERED_SECONDS * 2)

    assert first.loaded == ["http://work.local:8770/grove"]
    assert second.loaded == []
    assert shown == [1]


def test_a_remote_window_keeps_each_groves_zoom_in_its_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(remote.settings, "path", lambda: tmp_path / "grove-window.json")
    api = remote._GroveApi(
        ["http://a/"], lambda: False, lambda at: None, lambda: None, lambda: None
    )
    api.keep_zoom("http://a", {"views": {"1x1": {}}})

    assert api.zoom("http://a") == {"views": {"1x1": {}}}
    assert api.zoom("http://b") == {}
