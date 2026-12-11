"""Where the grove listens: it follows the place it is given, and speaks HTTPS with a certificate."""

import contextlib
import datetime
import http.client
import http.server
import ipaddress
import socket
import ssl
import threading
import time

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from lemonaid.stand import listen
from lemonaid.stand.pairing import gate


class _Hello(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "5")
        self.end_headers()
        self.wfile.write(b"hello")

    def log_message(self, *args):
        pass


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _answers(port: int, context: ssl.SSLContext | None = None) -> bool:
    connection = (
        http.client.HTTPSConnection("127.0.0.1", port, context=context, timeout=2)
        if context
        else http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    )
    try:
        connection.request("GET", "/")
        return connection.getresponse().read() == b"hello"
    except OSError:
        return False
    finally:
        connection.close()


def _running(places, port):
    """`listen.run` in a thread, with what it was told and a way to stop it."""
    told, stop = [], threading.Event()
    seen = threading.Event()

    def heard(place):
        told.append(place)
        seen.set()

    thread = threading.Thread(
        target=listen.run,
        args=(places, port, lambda g: _Hello, heard, 0.02, stop.is_set),
        daemon=True,
    )
    thread.start()
    return told, seen, stop, thread


def test_it_listens_only_while_there_is_a_place_and_says_so():
    port, here = _free_port(), {"place": None}
    told, seen, stop, thread = _running(lambda: here["place"], port)
    try:
        assert not seen.wait(0.1) and not _answers(port)

        here["place"] = listen.Place("127.0.0.1", gate.OPEN)
        assert seen.wait(2) and _answers(port)

        seen.clear()
        here["place"] = None
        assert seen.wait(2) and not _answers(port)
    finally:
        stop.set()
        thread.join(2)

    assert told == [listen.Place("127.0.0.1", gate.OPEN), None]


def test_a_connection_past_the_limit_is_closed_until_one_ends(monkeypatch):
    monkeypatch.setattr(listen, "CONNECTIONS", 1)
    port = _free_port()
    _, seen, stop, thread = _running(lambda: listen.Place("127.0.0.1", gate.OPEN), port)
    try:
        assert seen.wait(2)
        slow = socket.create_connection(("127.0.0.1", port))
        slow.sendall(b"GET / HTTP/1.1\r\n")  # and never the rest
        time.sleep(0.1)
        assert not _answers(port)

        slow.close()
        assert any(_answers(port) or time.sleep(0.05) for _ in range(100))  # once its thread ends
    finally:
        stop.set()
        thread.join(2)


def _certificate(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "grove test")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    (tmp_path / "grove.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "grove.key").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return tmp_path / "grove.crt", tmp_path / "grove.key"


def test_with_a_certificate_it_speaks_https_and_a_broken_handshake_spoils_nothing(tmp_path):
    cert, key = _certificate(tmp_path)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    trusting = ssl.create_default_context(cafile=str(cert))
    port = _free_port()
    _, seen, stop, thread = _running(lambda: listen.Place("127.0.0.1", gate.OPEN, tls), port)
    try:
        assert seen.wait(2)
        with socket.create_connection(("127.0.0.1", port)) as plain:
            plain.sendall(b"GET / HTTP/1.1\r\n\r\n")  # HTTP where HTTPS is expected
            with contextlib.suppress(ConnectionResetError):  # the server hangs up on it
                plain.recv(100)
        assert _answers(port, trusting)
    finally:
        stop.set()
        thread.join(2)


def test_a_peer_outside_the_gates_network_gets_no_tls_handshake(tmp_path):
    cert, key = _certificate(tmp_path)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    phone_only = gate.Gate(network=ipaddress.IPv4Network("10.66.12.1/32"))
    port = _free_port()
    _, seen, stop, thread = _running(lambda: listen.Place("127.0.0.1", phone_only, tls), port)
    try:
        assert seen.wait(2)
        trusting = ssl.create_default_context(cafile=str(cert))
        with (
            pytest.raises(OSError),
            socket.create_connection(("127.0.0.1", port), timeout=2) as plain,
        ):
            trusting.wrap_socket(plain, server_hostname="127.0.0.1")
    finally:
        stop.set()
        thread.join(2)


def test_leaving_a_place_ends_the_connections_opened_there():
    port, here = _free_port(), {"place": listen.Place("127.0.0.1", gate.OPEN)}
    _, seen, stop, thread = _running(lambda: here["place"], port)
    try:
        assert seen.wait(2)
        kept = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        kept.request("GET", "/")
        assert kept.getresponse().read() == b"hello"

        seen.clear()
        here["place"] = None
        assert seen.wait(2)
        try:
            kept.request("GET", "/")
            answered = kept.getresponse().read() == b"hello"
        except (OSError, http.client.HTTPException):
            answered = False
        assert not answered
    finally:
        stop.set()
        thread.join(2)


def test_a_connection_still_shaking_hands_ends_with_its_place(tmp_path):
    cert, key = _certificate(tmp_path)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    trusting = ssl.create_default_context(cafile=str(cert))
    port, here = _free_port(), {"place": listen.Place("127.0.0.1", gate.OPEN, tls)}
    _, seen, stop, thread = _running(lambda: here["place"], port)
    try:
        assert seen.wait(2)
        waiting = socket.create_connection(("127.0.0.1", port), timeout=2)  # no ClientHello yet
        time.sleep(0.1)

        seen.clear()
        here["place"] = None
        assert seen.wait(2)
        with (
            pytest.raises(OSError),
            trusting.wrap_socket(waiting, server_hostname="127.0.0.1") as late,
        ):
            late.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
            if not late.recv(100):
                raise ConnectionResetError("hung up")
    finally:
        stop.set()
        thread.join(2)


def test_a_connection_that_arrives_after_hanging_up_is_not_served():
    served = []

    class _Noting(http.server.BaseHTTPRequestHandler):
        def handle(self):
            served.append(True)

    server = listen._Server(("127.0.0.1", 0), _Noting, None, gate.OPEN)
    ours, theirs = socket.socketpair()
    try:
        server.hang_up()
        server.finish_request(ours, ("127.0.0.1", 1))
    finally:
        server.server_close()
        ours.close()
        theirs.close()

    assert served == []
