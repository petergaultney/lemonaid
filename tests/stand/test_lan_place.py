"""The certificate `stand serve --lan` serves on each home network when it makes its own."""

import datetime
import ipaddress

from lemonaid.stand import lan_place
from lemonaid.stand.pairing import certs, lan

_NOW = datetime.datetime.now(datetime.UTC)
_HOME = lan.Spot(
    "10.20.30.40", ipaddress.IPv4Network("10.20.30.0/24"), "02:00:5e:0a:0b:0c", "10.20.30.1", False
)


def _issued(tmp_path, spot):
    where = certs.folder(tmp_path, spot.router)
    certs.issue(where, certs.Network("grove-host.local", spot.address, spot.network, "x"), _NOW)
    return where


def test_a_network_without_its_certificate_gets_none(tmp_path):
    assert lan_place.own_tls(tmp_path, "grove-host.local", _HOME) is None


def test_the_same_certificate_is_the_same_context_until_it_is_reissued(tmp_path, monkeypatch):
    _issued(tmp_path, _HOME)
    first = lan_place.own_tls(tmp_path, "Grove-Host.local", _HOME)
    assert first is not None
    assert lan_place.own_tls(tmp_path, "grove-host.local", _HOME) is first

    with monkeypatch.context() as expired:
        expired.setattr(certs, "covers", lambda *args: False)
        _issued(tmp_path, _HOME)
    assert lan_place.own_tls(tmp_path, "grove-host.local", _HOME) is not first


def test_a_certificate_that_fails_to_load_is_tried_again(tmp_path, monkeypatch):
    _issued(tmp_path, _HOME)
    loads = iter([OSError("caught mid-read")])

    def flaky(cert, key):
        failure = next(loads, None)
        if failure:
            raise failure
        return real(cert, key)

    real = lan_place.context
    monkeypatch.setattr(lan_place, "context", flaky)
    assert lan_place.own_tls(tmp_path, "grove-host.local", _HOME) is None
    assert lan_place.own_tls(tmp_path, "grove-host.local", _HOME) is not None


def test_a_new_lease_in_the_same_slash_24_keeps_the_certificate(tmp_path):
    _issued(tmp_path, _HOME)
    moved = lan.Spot("10.20.30.200", _HOME.network, _HOME.router, _HOME.gateway, False)
    elsewhere = lan.Spot(
        "10.20.31.5", ipaddress.IPv4Network("10.20.0.0/16"), _HOME.router, "", False
    )

    assert lan_place.own_tls(tmp_path, "grove-host.local", moved) is not None
    assert lan_place.own_tls(tmp_path, "grove-host.local", elsewhere) is None


def test_a_generation_replaced_mid_load_is_read_again(tmp_path, monkeypatch):
    _issued(tmp_path, _HOME)
    real = lan_place.context
    first = [True]

    def replaced(cert, key):
        if first.pop() if first else False:
            _issued(tmp_path, _HOME)
            raise FileNotFoundError(cert)
        return real(cert, key)

    monkeypatch.setattr(lan_place, "context", replaced)
    assert lan_place.own_tls(tmp_path, "grove-host.local", _HOME) is not None
