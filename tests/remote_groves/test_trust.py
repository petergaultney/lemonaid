"""Connecting to a stand whose certificate comes from an authority made on its own machine."""

import dataclasses
import datetime
import ipaddress
import ssl
import threading
import time

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from lemonaid.remote_groves import connections, follower, snapshots, stand_client
from lemonaid.stand import changes
from lemonaid.stand.pairing import codes, gate
from tests.remote_groves import shared
from tests.remote_groves.test_cli import _run
from tests.remote_groves.test_follower import _until

HOME = gate.Gate(
    frozenset({"127.0.0.1"}), ipaddress.IPv4Network("127.0.0.0/8"), pairing=True, secure=True
)


def _signed(subject: str, key, issuer: x509.Name, signer, *extensions) -> x509.Certificate:
    now = datetime.datetime.now(datetime.UTC)
    made = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)]))
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), False
        )
    )
    for extension, critical in extensions:
        made = made.add_extension(extension, critical)
    return made.sign(signer, hashes.SHA256())


def _pem(key) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _made(folder, address: str = "127.0.0.1") -> tuple[str, ssl.SSLContext]:
    """An authority's certificate file, and a server's TLS with a certificate from it."""
    folder.mkdir(exist_ok=True)
    root, leaf = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Orchard CA")])
    usage = dict.fromkeys(
        ("digital_signature", "content_commitment", "key_encipherment", "data_encipherment",
         "key_agreement", "encipher_only", "decipher_only"), False,
    )  # fmt: skip
    authority = _signed(
        "Orchard CA", root, name, root,
        (x509.BasicConstraints(True, 0), True),
        (x509.KeyUsage(key_cert_sign=True, crl_sign=True, **usage), True),
    )  # fmt: skip
    names = x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))])
    cert = _signed(
        "orchard.local",
        leaf,
        name,
        root,
        (x509.BasicConstraints(False, None), True),
        (names, False),
        (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False),
    )
    for file, content in {
        "ca.crt": authority.public_bytes(serialization.Encoding.PEM),
        "ca.key": _pem(root),
        "grove.crt": cert.public_bytes(serialization.Encoding.PEM),
        "grove.key": _pem(leaf),
    }.items():
        (folder / file).write_bytes(content)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(folder / "grove.crt", folder / "grove.key")
    return str(folder / "ca.crt"), tls


def test_a_home_network_stand_connects_with_its_authority_which_is_kept(monkeypatch, tmp_path):
    ca, tls = _made(tmp_path)
    calls = shared.Calls(shared.grove(monkeypatch))
    with shared.stand(calls, changes.Changes(), HOME, tls) as url:
        with pytest.raises(SystemExit, match="pass --ca ca.crt"):
            _run("connect", url, codes.issue(time.time()).typed)
        assert connections.listed() == []

        _run("connect", url, codes.issue(time.time()).typed, "--ca", ca)
        (first,) = connections.listed()
        next(iter(stand_client.signs(first)))
        assert stand_client.grove(first)["blocks"]
        assert len(snapshots.read()) == 1

        _run("connect", url, codes.issue(time.time()).typed)
        (second,) = connections.listed()
        assert (second.id, second.ca) == (first.id, first.ca) and second.cookie != first.cookie
        with pytest.raises(stand_client.Untrusted):
            stand_client.grove(dataclasses.replace(second, ca=""))


def test_the_service_follows_such_a_stand_and_says_when_it_goes(monkeypatch, tmp_path):
    ca, tls = _made(tmp_path)
    monkeypatch.setattr(follower, "_CHECK_SECONDS", 0.0)
    monkeypatch.setattr(follower, "_POLL_SECONDS", 0.01)
    service, quitting = follower.service(), threading.Event()
    calls, seen = shared.Calls(shared.grove(monkeypatch)), changes.Changes()
    with shared.stand(calls, seen, HOME, tls) as url:
        _run("connect", url, codes.issue(time.time()).typed, "--ca", ca)
        (connection,) = connections.listed()
        service.tick(quitting)
        _until(lambda: sum(seen._open.values()) == 1)
        assert snapshots.problem(connection, time.time()) == ""

    seen.saw("a change ends the open stream's wait")
    _until(lambda: "refused" in snapshots.problem(connection, time.time()))
    service.join()


def test_an_authority_vouches_neither_for_another_ones_stand_nor_for_another_address(
    monkeypatch, tmp_path
):
    mine, _ = _made(tmp_path / "mine")
    _, others = _made(tmp_path / "other")
    elsewhere_ca, elsewhere = _made(tmp_path / "elsewhere", "192.0.2.7")
    calls = shared.Calls(shared.grove(monkeypatch))
    for ca, tls in ((mine, others), (elsewhere_ca, elsewhere)):
        code = codes.issue(time.time())
        with (
            shared.stand(calls, changes.Changes(), HOME, tls) as url,
            pytest.raises(SystemExit, match="can't be trusted"),
        ):
            _run("connect", url, code.typed, "--ca", ca)
    assert connections.listed() == []


@pytest.mark.parametrize(
    ("file", "why"),
    [("ca.key", "private key"), ("gone.crt", "can't be read"), ("notes.txt", "no certificate"),
     ("torn.crt", "can't be read")],
)  # fmt: skip
def test_what_is_not_an_authoritys_certificate_is_refused_before_connecting(tmp_path, file, why):
    _made(tmp_path)
    (tmp_path / "notes.txt").write_text("")
    (tmp_path / "torn.crt").write_text("-----BEGIN CERTIFICATE-----\nMIIB\n")
    with pytest.raises(SystemExit, match=why):
        _run("connect", "https://192.0.2.1:9", "ABCD-EFGH", "--ca", str(tmp_path / file))


def test_an_authority_is_for_https_only(tmp_path):
    ca, _ = _made(tmp_path)
    with pytest.raises(SystemExit, match="https"):
        _run("connect", "http://127.0.0.1:9", "--ca", ca)
