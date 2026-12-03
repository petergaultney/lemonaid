"""The names a tailnet server answers to."""

import json

from lemonaid.stand import tailnet


def _status(monkeypatch, dns_name: str) -> None:
    status = json.dumps({"Self": {"DNSName": dns_name}})
    monkeypatch.setattr(tailnet, "_tailscale", lambda *args: status if "status" in args else "")


def test_a_tailnet_server_answers_to_its_address_and_magicdns_names(monkeypatch):
    _status(monkeypatch, "Grove-Host.example.ts.net.")

    assert tailnet.names("100.64.0.1", frozenset({"Desk"})) == {
        "100.64.0.1",
        "grove-host.example.ts.net",
        "grove-host",
        "desk",
    }


def test_a_server_on_loopback_also_answers_to_localhost(monkeypatch):
    _status(monkeypatch, "")

    assert tailnet.names("127.0.0.1", frozenset()) == {"127.0.0.1", "localhost", "::1"}
