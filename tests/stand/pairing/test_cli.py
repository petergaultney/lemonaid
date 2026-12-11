"""`lemonaid stand pair`: a QR code and a typed code, and the first pairing records home."""

import argparse
import ipaddress
import ssl

import pytest

from lemonaid.stand import cli as web_cli
from lemonaid.stand import lan_place
from lemonaid.stand.pairing import certs, cli, codes, lan, network_ca, store

_NETWORK = ipaddress.IPv4Network("10.20.30.0/24")
_HOME = lan.Spot("10.20.30.40", _NETWORK, "02:00:5e:0a:0b:0c", "10.20.30.1", False)
_CAFE = lan.Spot("10.20.30.41", _NETWORK, "02:00:5e:ff:ff:ff", "10.20.30.1", False)
_PHONE = lan.Spot(
    "10.66.12.7", ipaddress.IPv4Network("10.66.12.0/24"), "86:2f:0a:11:22:33", "10.66.12.1", True
)


def _pair(new_home=False, url="", lasts=7, add_home=False, lan=False, view_only=False, ca=False):
    cli._cmd_pair(
        argparse.Namespace(
            label="",
            url=url,
            new_home=new_home,
            add_home=add_home,
            lasts=lasts,
            lan=lan,
            view_only=view_only,
            ca=ca,
        )
    )


_SSLIP = "{address}.sslip.io"


def _serving_lan(hotspot_name=""):
    with store.changing(cli.SERVED_FILE) as served:
        served.update(url="https://grove-host.local:8770", lan=True, hotspot_name=hotspot_name)


def test_pairing_needs_to_know_where_the_grove_is_served():
    with pytest.raises(SystemExit, match="stand serve --lan"):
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


def test_a_view_only_code_comes_with_the_command_that_uses_it(monkeypatch, capsys):
    _serving_lan()
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    _pair(view_only=True)
    out = capsys.readouterr().out
    typed = out.split("lemonaid grove connect https://10.20.30.40:8770 ")[1].split()[0]

    assert codes.redeem(typed, 0.0) == codes.Spent("", 7 * 86400.0, view_only=True)


def test_the_first_pairing_records_home_and_another_network_is_refused(monkeypatch):
    _serving_lan()
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    _pair()
    assert lan.home() == {_HOME.router}

    monkeypatch.setattr(lan, "here", lambda: _CAFE)
    with pytest.raises(SystemExit, match="--new-home"):
        _pair()

    _pair(add_home=True)
    assert lan.home() == {_HOME.router, _CAFE.router}

    _pair(new_home=True)
    assert lan.home() == {_CAFE.router}


_HOME_TLS, _HOTSPOT_TLS = ssl.create_default_context(), ssl.create_default_context()


def _placed(hotspot, home_tls=_HOME_TLS):
    return lan_place.place("Grove-Host.local", hotspot, lambda spot: home_tls, _HOTSPOT_TLS)


def test_the_server_listens_only_at_home(monkeypatch):
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    assert _placed(_SSLIP) is None

    lan.record_home(_HOME.router, keep_others=True)
    address, let_in, tls = _placed(_SSLIP)
    assert address == "10.20.30.40" and tls is _HOME_TLS
    assert let_in.hosts == {"10.20.30.40", "grove-host.local"}
    assert let_in.network == _HOME.network and let_in.pairing and let_in.secure

    assert _placed(_SSLIP, home_tls=None) is None  # no certificate for this network

    monkeypatch.setattr(lan, "here", lambda: _CAFE)
    assert _placed(_SSLIP) is None


def test_on_a_phones_hotspot_it_answers_only_the_phone_by_its_hotspot_name(monkeypatch):
    monkeypatch.setattr(lan, "here", lambda: _PHONE)
    assert _placed("") is None

    address, let_in, tls = _placed(_SSLIP)
    assert address == "10.66.12.7" and tls is _HOTSPOT_TLS
    assert let_in.hosts == {"10-66-12-7.sslip.io"}
    assert let_in.network == ipaddress.IPv4Network("10.66.12.1/32")
    assert let_in.pairing and let_in.secure


def test_a_hotspot_name_can_be_fixed(monkeypatch):
    monkeypatch.setattr(lan, "here", lambda: _PHONE)
    _, let_in, _ = _placed("Stand.Example.net")
    assert let_in.hosts == {"stand.example.net"}


def test_a_hotspot_is_never_home(monkeypatch):
    monkeypatch.setattr(lan, "here", lambda: _PHONE)
    _serving_lan(_SSLIP)
    for flags in ({"add_home": True}, {"new_home": True}):
        with pytest.raises(SystemExit, match="never recorded as home"):
            _pair(**flags)
    assert lan.home() == frozenset()

    lan.record_home(_PHONE.router, keep_others=True)  # as an earlier version could have
    assert _placed("") is None
    _, let_in, _ = _placed(_SSLIP)
    assert let_in.network == ipaddress.IPv4Network("10.66.12.1/32")


def test_pairing_on_a_hotspot_links_to_its_hotspot_name_and_records_no_home(monkeypatch, capsys):
    monkeypatch.setattr(lan, "here", lambda: _PHONE)
    _serving_lan()
    with pytest.raises(SystemExit, match="--hotspot-name"):
        _pair()

    _serving_lan(_SSLIP)
    monkeypatch.setattr(cli, "segno", None)
    _pair()

    assert "open https://10-66-12-7.sslip.io:8770/pair and type" in capsys.readouterr().out
    assert lan.home() == frozenset()


def test_a_second_server_leaves_pairing_with_the_first(monkeypatch, capsys):
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    web_cli._note_served("http://100.64.0.1:8770", lan=False, second=False)
    web_cli._note_served("https://grove-host.local:8770", lan=True, second=True)

    _pair()
    assert "open http://100.64.0.1:8770/pair and type" in capsys.readouterr().out
    assert not lan.home()

    _pair(lan=True)
    assert "open https://grove-host.local:8770/pair" in capsys.readouterr().out
    assert lan.home() == {_HOME.router}


def test_a_second_server_gives_back_the_address_it_had_taken():
    web_cli._note_served("http://127.0.0.1:8770", lan=False, second=False)
    _serving_lan()
    web_cli._note_served("https://grove-host.local:8770", lan=True, second=True)

    with pytest.raises(SystemExit, match=r"--url .* or --lan"):
        _pair()
    assert store.read(cli.SERVED_FILE)["local"] == "http://127.0.0.1:8770"


def test_the_home_network_server_started_last_is_the_one_paired_with(monkeypatch, capsys):
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    _serving_lan()
    web_cli._note_served("https://grove-host.local:8771", lan=True, second=True)
    _pair(lan=True)
    assert "open https://grove-host.local:8771/pair" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="Pass --url"):
        _pair()

    web_cli._note_served("https://grove-host.local:8772", lan=True, second=False)
    for home in (False, True):
        _pair(lan=home)
        assert "open https://grove-host.local:8772/pair" in capsys.readouterr().out


def test_a_new_router_is_retried_with_the_same_server(monkeypatch):
    web_cli._note_served("https://grove-host.local:8770", lan=True, second=True)
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    _pair(lan=True)

    monkeypatch.setattr(lan, "here", lambda: _CAFE)
    with pytest.raises(SystemExit, match="stand pair --lan --new-home"):
        _pair(lan=True)


def test_pairing_at_home_needs_a_server_there():
    web_cli._note_served("http://100.64.0.1:8770", lan=False, second=False)

    with pytest.raises(SystemExit, match="stand serve --lan"):
        _pair(lan=True)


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


def test_with_its_own_certificates_each_new_home_gets_a_ca_before_the_code(monkeypatch):
    with store.changing(cli.SERVED_FILE) as served:
        served.update(url="https://grove-host.local:8770", lan=True, own_tls=True)
    offered = []
    monkeypatch.setattr(network_ca, "hand_over", lambda *args: offered.append(args))
    monkeypatch.setattr(cli, "segno", None)
    root = store.folder() / certs.FOLDER

    monkeypatch.setattr(lan, "here", lambda: _HOME)
    _pair()
    assert [o[1] for o in offered] == [8771]
    _pair()
    assert len(offered) == 1
    _pair(ca=True)
    assert len(offered) == 2

    monkeypatch.setattr(lan, "here", lambda: _CAFE)
    _pair(add_home=True)
    assert len(offered) == 3
    assert {p.name for p in root.iterdir()} == {"02-00-5e-0a-0b-0c", "02-00-5e-ff-ff-ff"}

    _pair(new_home=True)
    assert len(offered) == 3
    assert [p.name for p in root.iterdir()] == ["02-00-5e-ff-ff-ff"]


def test_with_a_given_certificate_pairing_makes_no_ca(monkeypatch):
    _serving_lan()
    monkeypatch.setattr(lan, "here", lambda: _HOME)
    monkeypatch.setattr(cli, "segno", None)
    _pair()

    assert not (store.folder() / certs.FOLDER).exists()
