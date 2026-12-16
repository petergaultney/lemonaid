"""Making a network's CA and handing it to a phone over a one-time link."""

import http.client
import ipaddress
import socket
import threading
import urllib.error
import urllib.request

import pytest

from lemonaid.stand.pairing import certs, lan, network_ca

_SPOT = lan.Spot(
    "10.20.30.40", ipaddress.IPv4Network("10.20.30.0/24"), "02:00:5e:0a:0b:0c", "10.20.30.1", False
)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _offering(monkeypatch, network):
    """`hand_over` in a thread, not interactive, at a known link."""
    monkeypatch.setattr(network_ca.secrets, "token_urlsafe", lambda n: "t0ken")
    monkeypatch.setattr(network_ca, "segno", None)
    port = _free_port()
    thread = threading.Thread(
        target=network_ca.hand_over,
        args=("127.0.0.1", port, network, b"the CA", "lemonaid.crt", "AB:CD", False),
        daemon=True,
    )
    thread.start()
    return f"http://127.0.0.1:{port}", thread


def _get(url: str) -> bytes | int:
    for _ in range(100):  # until the server is up
        try:
            with urllib.request.urlopen(url, timeout=2) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            return error.code
        except urllib.error.URLError:
            threading.Event().wait(0.02)
    raise AssertionError("never answered")


def test_the_ca_is_served_only_at_its_link_and_the_offer_ends_once_taken(monkeypatch, capsys):
    base, thread = _offering(monkeypatch, ipaddress.IPv4Network("127.0.0.0/8"))

    assert _get(f"{base}/other/lemonaid.crt") == 404
    assert _get(f"{base}/t0ken/lemonaid.crt") == b"the CA"
    thread.join(2)

    assert not thread.is_alive()
    out = capsys.readouterr().out
    assert "127.0.0.1 downloaded the CA" in out and "    AB:CD\n" in out
    told = [out.index(w) for w in ("t0ken", "airplane mode", "Install it", "AB:CD", "back online")]
    assert told == sorted(told)  # offline before the install, online only after the comparison


def test_only_the_first_download_gets_the_ca_even_before_enter(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: entered.wait(5))
    entered = threading.Event()
    monkeypatch.setattr(network_ca.secrets, "token_urlsafe", lambda n: "t0ken")
    monkeypatch.setattr(network_ca, "segno", None)
    port = _free_port()
    thread = threading.Thread(
        target=network_ca.hand_over,
        args=("127.0.0.1", port, ipaddress.IPv4Network("127.0.0.0/8"), b"ca", "x.crt", "AB", True),
        daemon=True,
    )
    thread.start()
    try:
        assert _get(f"http://127.0.0.1:{port}/t0ken/x.crt") == b"ca"
        assert _get(f"http://127.0.0.1:{port}/t0ken/x.crt") == 404
    finally:
        entered.set()
        thread.join(2)


def test_the_offer_ends_on_its_own_while_waiting_for_enter(monkeypatch):
    monkeypatch.setattr(network_ca, "OFFER_SECONDS", 0.1)
    entered = threading.Event()
    monkeypatch.setattr("builtins.input", lambda prompt: entered.wait(5))
    monkeypatch.setattr(network_ca, "segno", None)
    port = _free_port()
    thread = threading.Thread(
        target=network_ca.hand_over,
        args=("127.0.0.1", port, ipaddress.IPv4Network("127.0.0.0/8"), b"ca", "x.crt", "AB", True),
        daemon=True,
    )
    thread.start()
    threading.Event().wait(0.5)
    try:
        with pytest.raises((urllib.error.URLError, ConnectionError)):
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)
    finally:
        entered.set()
        thread.join(2)


def test_a_peer_outside_the_network_gets_nothing(monkeypatch):
    base, thread = _offering(monkeypatch, ipaddress.IPv4Network("10.0.0.0/8"))

    assert _get(f"{base}/t0ken/lemonaid.crt") == 404
    assert thread.is_alive()


def test_a_ca_is_made_once_per_network_and_offered_when_new_or_asked(monkeypatch, tmp_path, capsys):
    offered = []
    monkeypatch.setattr(network_ca, "hand_over", lambda *args: offered.append(args))

    network_ca.trusted(tmp_path, _SPOT, "grove-host.local", 8771, False, False)
    assert len(offered) == 1 and "deleted its key" in capsys.readouterr().out
    where = certs.folder(tmp_path, _SPOT.router)
    ca = (certs.generation(where) / certs.CA).read_bytes()
    address, port, network, ca_der, filename, fingerprint, _ = offered[0]
    assert (address, port, network) == ("10.20.30.40", 8771, _SPOT.network)
    assert filename == "lemonaid-10.20.30.0-24.crt" and ca_der == certs.der(ca)
    assert fingerprint == certs.fingerprint(ca_der)

    network_ca.trusted(tmp_path, _SPOT, "grove-host.local", 8771, False, False)
    assert len(offered) == 1 and (certs.generation(where) / certs.CA).read_bytes() == ca

    network_ca.trusted(tmp_path, _SPOT, "grove-host.local", 8771, True, False)
    assert len(offered) == 2 and (certs.generation(where) / certs.CA).read_bytes() == ca


def test_without_the_pair_extra_it_says_what_to_install(monkeypatch, tmp_path):
    monkeypatch.setattr(certs, "x509", None)

    with pytest.raises(SystemExit, match="`pair` extra"):
        network_ca.trusted(tmp_path, _SPOT, "grove-host.local", 8771, False, False)


def test_a_connection_opened_before_the_deadline_gets_nothing_after_it(monkeypatch):
    monkeypatch.setattr(network_ca, "OFFER_SECONDS", 0.3)
    monkeypatch.setattr(network_ca.secrets, "token_urlsafe", lambda n: "t0ken")
    server, taken = network_ca._offered(
        "127.0.0.1", _free_port(), "/t0ken/x.crt", b"ca", ipaddress.IPv4Network("127.0.0.0/8")
    )
    try:
        held = http.client.HTTPConnection(*server.server_address, timeout=2)
        held.connect()
        threading.Event().wait(0.5)
        held.request("GET", "/t0ken/x.crt")
        assert held.getresponse().status == 404 and not taken.is_set()
    finally:
        network_ca._closed(server)
