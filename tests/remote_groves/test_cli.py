import argparse
import time

import pytest

from lemonaid.remote_groves import cli, connections, snapshots
from lemonaid.stand import changes
from lemonaid.stand.pairing import codes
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


@pytest.mark.parametrize("url", ["orchard", "ftp://orchard", "https://ada:pw@orchard"])
def test_what_is_not_a_stands_address_is_refused(url):
    with pytest.raises(SystemExit, match="is not a stand's address"):
        _run("connect", url)
