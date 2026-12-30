"""Whose pages the window for other groves shows."""

from lemonaid.grove.window import far_address
from lemonaid.remote_groves.connections import Connection


def _orchard(url: str) -> Connection:
    return Connection("a", url, "Orchard", "", "")


def test_only_a_connected_groves_own_address_is_its_page():
    orchard = _orchard("https://orchard:8770")

    assert far_address.of("https://orchard:8770/lemon?channel=c%3A1", [orchard]) == orchard
    for other in ("https://orchard/lemon", "http://orchard:8770/", "https://o.test/", "obsidian:x"):
        assert far_address.of(other, [orchard]) is None


def test_its_window_goes_nowhere_else_and_never_to_another_port_of_its_host():
    orchard = _orchard("https://orchard")
    stays = lambda url, main=True: far_address.stays(url, main, orchard)  # noqa: E731

    assert stays("https://orchard:443/brief") and stays("about:blank")
    assert not stays("https://orchard:8771/") and not stays("https://o.test/")
    assert not stays("http://orchard/", main=False) and not stays(
        "https://orchard:8771/", main=False
    )
    assert stays("https://o.test/", main=False)
