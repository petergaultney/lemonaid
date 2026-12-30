import pytest

pytest.importorskip("AppKit")  # the window needs macOS

from lemonaid.grove.window.macos import zooming  # noqa: E402

_ZERO, _A = 29, 0
_CMD_SHIFT = zooming.NSEventModifierFlagCommand | zooming.NSEventModifierFlagShift


class _Window:
    def __init__(self) -> None:
        self.did: list[str] = []

    def zoom_(self, _sender: object) -> None:
        self.did.append("zoom")

    def miniaturize_(self, _sender: object) -> None:
        self.did.append("minimize")


@pytest.mark.parametrize(
    ("action", "did"),
    [
        ("", ["zoom"]),
        ("Maximize", ["zoom"]),
        ("Fill", ["zoom"]),
        ("Minimize", ["minimize"]),
        ("None", []),
        ("Do Nothing", []),
    ],
)
def test_a_double_click_does_what_the_macos_setting_says(action: str, did: list[str]) -> None:
    window = _Window()
    zooming.double_clicked(window, action)
    assert window.did == did


class _Key:
    def __init__(self, code: int, mods: int, window: _Window, repeat: bool = False) -> None:
        self._code, self._mods, self._window, self._repeat = code, mods, window, repeat

    def keyCode(self) -> int:
        return self._code

    def modifierFlags(self) -> int:
        return self._mods

    def window(self) -> _Window:
        return self._window

    def isARepeat(self) -> bool:
        return self._repeat


def test_cmd_shift_0_zooms_once_however_long_it_is_held() -> None:
    window = _Window()
    pressed = [_Key(_ZERO, _CMD_SHIFT, window), *(_Key(_ZERO, _CMD_SHIFT, window, True),) * 2]
    assert [zooming._seen(key) for key in pressed] == [None, None, None]
    assert window.did == ["zoom"]


@pytest.mark.parametrize(
    ("code", "mods"),
    [(_A, _CMD_SHIFT), (_ZERO, zooming.NSEventModifierFlagCommand), (_ZERO, 0)],
)
def test_other_keys_reach_the_page(code: int, mods: int) -> None:
    window = _Window()
    key = _Key(code, mods, window)
    assert zooming._seen(key) is key
    assert window.did == []
