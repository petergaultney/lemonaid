"""`lemonaid grove pair`: a QR code and a typed code, and the first pairing records home."""

import argparse
import ipaddress

import pytest

from lemonaid.grove.web import cli as web_cli
from lemonaid.grove.web.pairing import cli, codes, lan, store

_HOME = lan.Spot("10.20.30.40", ipaddress.IPv4Network("10.20.30.0/24"), "02:00:5e:0a:0b:0c")
_CAFE = lan.Spot("10.20.30.41", ipaddress.IPv4Network("10.20.30.0/24"), "02:00:5e:ff:ff:ff")


def _pair(new_home=False, url="", lasts=7):
    cli._cmd_pair(argparse.Namespace(label="", url=url, new_home=new_home, lasts=lasts))


def _serving_lan():
    with store.changing(cli.SERVED_FILE) as served:
        served.update(url="https://grove-host.local:8770", lan=True)


def test_pairing_needs_to_know_where_the_grove_is_served():
    with pytest.raises(SystemExit, match="grove serve --lan"):
        _pair()


def test_pair_prints_a_link_and_a_code_that_pairs(monkeypatch, capsys):
    _serving_lan()
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    _pair(lasts=3)
    out = capsys.readouterr().out
    typed = out.split("and type ")[1].split()[0]

    assert (
        "open https://grove-host.local:8770/pair (or https://10.20.30.40:8770/pair) and type" in out
    )
    assert codes.redeem(typed, 0.0) == codes.Spent("", 3 * 86400.0)


def test_the_first_pairing_records_home_and_another_network_is_refused(monkeypatch):
    _serving_lan()
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    _pair()
    assert lan.home() == _HOME.router

    monkeypatch.setattr(lan, "here", lambda: _CAFE)
    with pytest.raises(SystemExit, match="--new-home"):
        _pair()

    _pair(new_home=True)
    assert lan.home() == _CAFE.router


def test_the_server_listens_only_at_home(monkeypatch):
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    assert web_cli._home_place(8770, "Grove-Host.local", True) is None

    lan.record_home(_HOME.router)
    address, let_in = web_cli._home_place(8770, "Grove-Host.local", True)
    assert address == "10.20.30.40"
    assert let_in.hosts == {"10.20.30.40:8770", "grove-host.local:8770"}
    assert let_in.network == _HOME.network and let_in.pairing and let_in.secure

    monkeypatch.setattr(lan, "here", lambda: _CAFE)
    assert web_cli._home_place(8770, "Grove-Host.local", True) is None


def test_pair_refuses_a_device_that_lasts_no_time():
    _serving_lan()

    with pytest.raises(SystemExit, match="--lasts"):
        _pair(lasts=0)


def test_a_phones_qr_code_goes_to_the_address_since_phones_may_not_know_the_name(monkeypatch):
    _serving_lan()
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    made = []
    monkeypatch.setattr(
        cli.segno, "make", lambda content, **kwargs: made.append(content) or _Quiet()
    )
    _pair()

    assert made[0].startswith("https://10.20.30.40:8770/pair#")


class _Quiet:
    def terminal(self, **kwargs):
        pass


def test_without_the_pair_extra_a_phone_is_given_the_link_to_type(monkeypatch, capsys):
    _serving_lan()
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    monkeypatch.setattr(cli, "segno", None)
    _pair()
    out = capsys.readouterr().out

    assert "`pair` extra" in out and "open https://10.20.30.40:8770/pair and type" in out
