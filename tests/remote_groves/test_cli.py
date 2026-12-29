import argparse
import json
import time
import urllib.request

import pytest

from lemonaid import grove_name
from lemonaid.config import Config
from lemonaid.grove.window import api
from lemonaid.remote_groves import cli, connections, opening, snapshots
from lemonaid.stand import browser_calls, changes
from lemonaid.stand.pairing import codes, store
from tests.remote_groves import shared
from tests.remote_groves.test_follower import PAIRING


def _run(*argv: str) -> None:
    parser = argparse.ArgumentParser()
    cli.add_parsers(parser.add_subparsers())
    args = parser.parse_args(argv)
    args.func(args)


def test_connecting_names_the_grove_as_it_names_itself(monkeypatch, capsys):
    with shared.stand(shared.Calls(shared.grove(monkeypatch)), changes.Changes()) as url:
        _run("connect", f"{url}/grove")

        assert "Connected to Orchard: 3 lemons" in capsys.readouterr().out
        assert [c.url for c in connections.listed()] == [url]
        _run("connected")
        assert "online" in capsys.readouterr().out

    _run("disconnect", "Orchard")
    assert (connections.listed(), snapshots.read()) == ([], [])


def test_a_grove_nobody_named_goes_by_its_machine_and_not_its_address(monkeypatch, capsys):
    monkeypatch.setattr(grove_name, "host", lambda: "maple")
    calls = shared.Calls(shared.grove(monkeypatch), name="")
    with shared.stand(calls, changes.Changes()) as url:
        with store.changing("connected.json") as saved:  # as an earlier version named it
            saved["groves"] = {"g1": {"url": url, "name": "127.0.0.1", "cookie": ""}}
        _run("connect", url)
        assert "Connected to maple:" in capsys.readouterr().out
        assert [(r.name, r.color) for r in snapshots.read()] == [
            ("maple", grove_name.hued(f"{url}/"))
        ]

        calls.named = grove_name.GroveName("Orchard", "#3a7bd5")
        _run("connect", url)
        assert [(r.name, r.color) for r in snapshots.read()] == [("Orchard", "#3a7bd5")]
        _run("connect", url, "--name", "Ada's grove")
        _run("connect", url)
        assert [r.name for r in snapshots.read()] == ["Ada's grove"]


def test_a_name_that_is_its_address_too_is_kept_when_it_was_asked_for(monkeypatch):
    with shared.stand(shared.Calls(shared.grove(monkeypatch)), changes.Changes()) as url:
        for argv in (["--name", "127.0.0.1"], []):
            _run("connect", url, *argv)
            assert [r.name for r in snapshots.read()] == ["127.0.0.1"]


@pytest.mark.parametrize("named", ["Pear", ["Pear"], {"name": 3, "color": {}}, None])
def test_a_grove_that_names_itself_badly_goes_by_its_machine(named):
    connection = connections.Connection("g1", "https://orchard:8770", "")
    data = {"named": named, "host": "maple"}
    remote = snapshots.Remote(connection, None, data, 0.0, "")
    assert (remote.name, remote.color) == ("maple", grove_name.hued("https://orchard:8770/"))


def test_a_grove_nobody_colored_has_the_color_of_the_address_browsers_open():
    for also in ("https://orchard.example", "https://orchard.example:443"):
        at = connections.Connection("g1", "https://192.168.1.20:8770", "", also=also)
        color = snapshots.Remote(at, None, {}, 0.0, "").color
        assert color == grove_name.hued("https://orchard.example/")


def test_a_stand_that_pairs_browsers_asks_for_a_code_and_keeps_its_id_when_paired_again(
    monkeypatch,
):
    calls = shared.Calls(shared.grove(monkeypatch))
    with shared.stand(calls, changes.Changes(), PAIRING) as url:
        with pytest.raises(SystemExit, match="lemonaid stand pair"):
            _run("connect", url)
        assert connections.listed() == []

        _run("connect", url, codes.issue(time.time()).typed, "--name", "Ada's grove")
        (first,) = connections.listed()
        _run("connect", url, codes.issue(time.time()).typed)
        (second,) = connections.listed()

    assert (first.id, first.name) == (second.id, second.name)
    assert first.cookie != second.cookie


@pytest.mark.parametrize(
    "url",
    [
        "orchard",
        "ftp://orchard",
        "https://ada:pw@orchard",
        "https://orchard:bad",
        "https://an orchard",
    ],
)
def test_what_is_not_a_stands_address_is_refused(url):
    with pytest.raises(SystemExit, match="is not a stand's address"):
        _run("connect", url)
    with pytest.raises(SystemExit, match="is not a stand's address"):
        _run("connect", "https://orchard", "--also", url)


PAGES = {"lemon": (b"a lemon", "text/plain"), "elsewhere": (b"elsewhere", "text/plain")}


def test_other_devices_are_sent_to_a_groves_other_address_until_it_is_taken_back(monkeypatch):
    here = browser_calls.WebApi(
        api.Shared(Config()),
        None,
        {},
        **dict.fromkeys(("hide", "refresh", "leave", "stick", "drag", "home"), lambda: None),
    )
    with (
        shared.stand(shared.Calls(shared.grove(monkeypatch)), changes.Changes()) as url,
        shared.stand(here, changes.Changes(), pages=PAGES) as served,
    ):
        page = f"{url}/lemon?channel=a"

        def pages(asked: str) -> list[str]:
            request = urllib.request.Request(
                f"{served}/api/remote_visit",
                json.dumps([asked]).encode(),
                {"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request) as response:
                return json.loads(response.read())["pages"]

        _run("connect", url)
        assert pages(page) == [page]

        _run("connect", url, "--also", "https://orchard.tail.example/grove")
        _run("connect", url)
        assert pages(page) == ["https://orchard.tail.example/lemon?channel=a", page]
        (grove,) = connections.listed()
        assert pages(opening.channel(grove.id, "a")) == pages(page)
        assert opening.visit(page)["channel"] == opening.channel(grove.id, "a")
        assert "no longer connected" in opening.visit(f"{url}0/lemon?channel=a")["problem"]
        with urllib.request.urlopen(f"{served}/lemon?channel=codex:1") as response:
            assert response.read() == b"a lemon"
        with urllib.request.urlopen(
            f"{served}/lemon?channel={opening.channel(grove.id, 'a')}"
        ) as r:
            assert (r.url.split("/")[-1].split("?")[0], r.read()) == ("elsewhere", b"elsewhere")

        _run("connect", url, "--also", "")
        assert pages(page) == [page]
