import pytest

from lemonaid.pages.comments import readers

from .shared import page


def _kept(name: str, device: str = "") -> str:
    return readers.set_cookie(name, device, False).split(";")[0].partition("=")[2]


def _paired(device: str) -> bool:
    return device == "phone"


@pytest.mark.parametrize(
    ("kept", "here", "who"),
    [
        (("", "phone"), False, ("Ada", "owner")),
        (("Ada", "phone"), False, ("Ada", "owner")),
        (("Grace", "phone"), False, ("Grace", "named")),
        (("Grace", "lost-phone"), False, (readers.UNNAMED, "link")),
        (("", ""), False, (readers.UNNAMED, "link")),
        (None, False, (readers.UNNAMED, "link")),
        (None, True, ("Ada", "owner")),
        (("Grace", "phone"), True, ("Grace", "owner")),
    ],
)
def test_who_a_cookie_says_is_reading(kept, here, who):
    cookie = _kept(*kept) if kept else ""
    assert readers.by_cookie(cookie, "Ada", _paired, here)[:2] == who


def test_a_cookie_the_stand_didnt_sign_is_nobodys():
    good = _kept("", "phone")
    for cookie in (good[:-1] + ("0" if good[-1] != "0" else "1"), "caf\u00e9.\u00e9", "x", "."):
        assert readers.by_cookie(cookie, "Ada", _paired, False) == readers.LINK


def test_a_pass_is_good_for_one_page_while_its_device_is_paired(tmp_path):
    on, other = page(tmp_path), page(tmp_path, name="other")
    given = readers.pass_for(on, readers.Reader("Ada", "owner", "phone"))

    assert readers.by_pass(on, given, "Mallory", _paired)[:2] == ("Ada", "owner")
    assert readers.by_pass(other, given, "", _paired) is None
    assert readers.by_pass(on, given, "", lambda device: False) is None
    assert readers.by_pass(on, _kept("", "phone"), "", _paired) is None
    assert readers.by_pass(on, "", " Grace\n(your user) ", _paired)[:2] == (
        "Grace (your user)",
        "link",
    )
    assert readers.pass_for(on, readers.LINK) == ""
