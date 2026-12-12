"""The CA and certificate `stand pair` makes for a home network."""

import concurrent.futures
import contextlib
import datetime
import ipaddress
import socket
import ssl
import subprocess
import threading

import pytest
from cryptography import x509

from lemonaid.stand.pairing import certs

_NOW = datetime.datetime.now(datetime.UTC)
_HERE = certs.Network(
    "grove-host.local", "192.168.1.20", ipaddress.IPv4Network("192.168.1.0/24"), "192.168.1.1"
)


def _issued(where):
    certs.issue(where, _HERE, _NOW)
    return certs.generation(where)


def _handshake(where, asked: str) -> None:
    """A TLS handshake with the grove's certificate, by a client that trusts only the CA."""
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(where / certs.CERT, where / certs.KEY)
    client = ssl.create_default_context(cafile=str(where / certs.CA))
    ours, theirs = socket.socketpair()
    accepting = threading.Thread(
        target=lambda: _quietly(lambda: server.wrap_socket(ours, server_side=True).close()),
        daemon=True,
    )
    accepting.start()
    try:
        with client.wrap_socket(theirs, server_hostname=asked):
            pass
    finally:
        theirs.close()
        accepting.join(2)


def _quietly(call):
    with contextlib.suppress(OSError):  # the client refusing the certificate
        call()


def test_a_client_trusting_the_ca_accepts_the_laptops_name_and_any_address_but_the_routers(
    tmp_path,
):
    generation = _issued(tmp_path)

    for asked in ("grove-host.local", "192.168.1.20", "192.168.1.201"):
        _handshake(generation, asked)
    for refused in ("192.168.1.1", "192.168.2.20", "example.com"):
        with pytest.raises(ssl.SSLCertVerificationError):
            _handshake(generation, refused)


def test_no_ca_key_is_kept_and_the_grove_key_is_private(tmp_path):
    generation = _issued(tmp_path)

    assert sorted(p.name for p in generation.iterdir()) == [certs.CA, certs.CERT, certs.KEY]
    assert (generation / certs.KEY).stat().st_mode & 0o077 == 0
    assert b"PRIVATE" not in (generation / certs.CA).read_bytes()


def test_a_reissue_that_fails_partway_leaves_the_last_generation_in_use(tmp_path, monkeypatch):
    first = _issued(tmp_path)
    ca = (first / certs.CA).read_bytes()
    written = certs._write

    def failing(path, content, mode):
        if path.name == certs.CA:
            raise OSError("disk full")
        written(path, content, mode)

    monkeypatch.setattr(certs, "covers", lambda *args: False)  # as if it had expired
    monkeypatch.setattr(certs, "_write", failing)
    with pytest.raises(OSError):
        certs.issue(tmp_path, _HERE, _NOW)

    assert certs.generation(tmp_path) == first and (first / certs.CA).read_bytes() == ca
    monkeypatch.setattr(certs, "_write", written)
    second = _issued(tmp_path)
    assert second != first and not first.exists()
    assert sorted(p.name for p in tmp_path.glob("gen-*")) == [second.name]


def test_every_certificate_is_valid_for_at_most_825_days(tmp_path):
    generation = _issued(tmp_path)
    for name in (certs.CA, certs.CERT):
        cert = x509.load_pem_x509_certificate((generation / name).read_bytes())
        lasts = cert.not_valid_after_utc - cert.not_valid_before_utc
        assert lasts <= datetime.timedelta(days=825)


def test_the_ca_is_constrained_to_the_laptops_name_and_slash_24(tmp_path):
    generation = _issued(tmp_path)
    ca = x509.load_pem_x509_certificate((generation / certs.CA).read_bytes())
    allowed = ca.extensions.get_extension_for_class(x509.NameConstraints)

    assert allowed.critical
    assert set(allowed.value.permitted_subtrees) == {
        x509.DNSName("grove-host.local"),
        x509.IPAddress(ipaddress.IPv4Network("192.168.1.0/24")),
    }


def test_covers_the_slash_24_of_a_larger_network_and_only_while_in_date(tmp_path):
    wide = certs.Network("grove-host.local", "10.4.7.9", ipaddress.IPv4Network("10.4.0.0/16"), "")
    certs.issue(tmp_path, wide, _NOW)
    generation = certs.generation(tmp_path)

    assert certs.covers(generation, "grove-host.local", "10.4.7.200", _NOW)
    assert not certs.covers(generation, "grove-host.local", "10.4.8.1", _NOW)
    assert not certs.covers(generation, "other.local", "10.4.7.9", _NOW)
    later = _NOW + datetime.timedelta(days=certs.VALID_DAYS + 1)
    assert not certs.covers(generation, "grove-host.local", "10.4.7.9", later)
    assert not certs.covers(tmp_path / "missing", "grove-host.local", "10.4.7.9", _NOW)


def test_the_fingerprint_is_the_one_openssl_shows(tmp_path):
    generation = _issued(tmp_path)
    shown = subprocess.run(
        ["openssl", "x509", "-noout", "-fingerprint", "-sha256", "-in", str(generation / certs.CA)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    assert shown.strip().endswith(
        certs.fingerprint(certs.der((generation / certs.CA).read_bytes()))
    )


def test_forget_keeps_only_the_networks_named(tmp_path):
    for router in ("02:00:00:00:00:01", "02:00:00:00:00:02"):
        certs.issue(certs.folder(tmp_path, router), _HERE, _NOW)
    certs.forget(tmp_path, {"02:00:00:00:00:02"})

    assert [p.name for p in tmp_path.iterdir()] == ["02-00-00-00-00-02"]


def test_overlapping_first_issuers_make_one_ca(tmp_path):
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        made = list(pool.map(lambda _: certs.issue(tmp_path, _HERE, _NOW), range(8)))

    assert made.count(True) == 1  # the rest found the network covered, so its CA stays valid

    generation = certs.generation(tmp_path)
    assert generation is not None and (generation / certs.CA).exists()
    assert [p.name for p in tmp_path.glob("gen-*")] == [generation.name]


def test_an_issuer_that_finds_the_network_covered_keeps_its_ca(tmp_path):
    first = _issued(tmp_path)

    assert not certs.issue(tmp_path, _HERE, _NOW)
    assert certs.generation(tmp_path) == first
