"""`stand serve --lan` on a phone's hotspot."""

import datetime
import socket
import ssl
import threading

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from lemonaid.stand import lan_place


def _context(tmp_path, stem, san):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, stem)])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(san)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    (tmp_path / f"{stem}.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / f"{stem}.key").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / f"{stem}.crt", tmp_path / f"{stem}.key")
    return context


def _served_name(server: ssl.SSLContext, asked: str) -> str:
    """The common name of the certificate *server* shows a client asking for *asked*."""
    ours, theirs = socket.socketpair()
    accepting = threading.Thread(
        target=lambda: server.wrap_socket(ours, server_side=True).close(), daemon=True
    )
    accepting.start()
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.check_hostname, client.verify_mode = False, ssl.CERT_NONE
    with client.wrap_socket(theirs, server_hostname=asked) as wrapped:
        shown = x509.load_der_x509_certificate(wrapped.getpeercert(binary_form=True))
    accepting.join(2)
    return shown.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value


def test_a_hotspot_name_gets_the_hotspot_certificate_and_any_other_the_home_one(tmp_path):
    home = _context(tmp_path, "home", "grove-host.local")
    template = "{address}.sslip.io"
    lan_place.answer_hotspot_names(home, _context(tmp_path, "hotspot", "*.sslip.io"), template)

    assert _served_name(home, lan_place.hotspot_name(template, "10.66.12.7")) == "hotspot"
    assert _served_name(home, "grove-host.local") == "home"
    assert _served_name(home, "evil.sslip.io") == "home"


def test_a_fixed_hotspot_name_gets_the_hotspot_certificate(tmp_path):
    home = _context(tmp_path, "home", "grove-host.local")
    lan_place.answer_hotspot_names(home, _context(tmp_path, "hotspot", "x"), "stand.example.net")

    assert _served_name(home, "Stand.Example.NET") == "hotspot"
    assert _served_name(home, "other.example.net") == "home"
