"""Telling that a page closed a stream, on plain sockets and on TLS ones."""

import os
import socket
import ssl
import subprocess
import threading

from lemonaid.stand import replies


def _tls_pair(tmp_path) -> tuple[ssl.SSLSocket, ssl.SSLSocket]:
    cert, key = tmp_path / "c.crt", tmp_path / "c.key"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=localhost", "-keyout", str(key), "-out", str(cert)],
        check=True, capture_output=True,
    )  # fmt: skip
    serving = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    serving.load_cert_chain(cert, key)
    asking = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    asking.load_verify_locations(cert)
    left, right = socket.socketpair()
    accepted: list[ssl.SSLSocket] = []
    thread = threading.Thread(
        target=lambda: accepted.append(serving.wrap_socket(left, server_side=True))
    )
    thread.start()
    page = asking.wrap_socket(right, server_hostname="localhost")
    thread.join(5)
    return accepted[0], page


def test_a_plain_socket_is_hung_up_only_once_its_peer_closes():
    ours, theirs = socket.socketpair()
    assert not replies._hung_up(ours)

    theirs.close()
    assert replies._hung_up(ours)


def test_a_tls_socket_is_hung_up_only_once_its_peer_closes(tmp_path):
    ours, page = _tls_pair(tmp_path)
    assert not replies._hung_up(ours)

    page.close()
    assert replies._hung_up(ours)


def test_a_tls_socket_whose_peer_sent_data_is_still_connected(tmp_path):
    ours, page = _tls_pair(tmp_path)
    page.sendall(b"x")
    assert not replies._hung_up(ours)


def test_a_tls_socket_holding_part_of_a_record_is_still_connected_and_does_not_block(tmp_path):
    ours, page = _tls_pair(tmp_path)
    ours.settimeout(None)
    os.write(page.fileno(), b"\x17")  # the first byte of an application-data record
    answered: list[bool] = []
    thread = threading.Thread(target=lambda: answered.append(replies._hung_up(ours)), daemon=True)
    thread.start()
    thread.join(1)

    assert answered == [False]
    assert ours.gettimeout() is None
