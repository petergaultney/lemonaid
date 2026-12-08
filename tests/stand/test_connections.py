"""A connection's lines in the connections log share its id and say where its time went."""

import http.client
import json
import socket
import threading
import time

from lemonaid.stand import connections, listen
from lemonaid.stand.pairing import gate


class _Hello(connections.Traced):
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


def test_a_request_is_logged_from_admission_to_close_under_one_connection_id(tmp_path, monkeypatch):
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path))
    port, up, stop = _free_port(), threading.Event(), threading.Event()
    thread = threading.Thread(
        target=listen.run,
        args=(
            lambda: ("127.0.0.1", gate.OPEN),
            port,
            lambda g: _Hello,
            None,
            lambda place: up.set(),
            0.02,
            stop.is_set,
        ),
        daemon=True,
    )
    thread.start()
    try:
        assert up.wait(2)
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        client.request("GET", "/groups?x=1")
        assert client.getresponse().read() == b"hello"
        client.request("GET", "/p/SECRETTOKEN/page?k=SECRETTOKEN")
        assert client.getresponse().read() == b"hello"
        client.close()
    finally:
        stop.set()
        thread.join(2)

    for _ in range(100):  # the connection's thread notes its close after the client has gone
        lines = [
            json.loads(line)
            for line in (tmp_path / "logs" / "web-grove-connections.jsonl").read_text().splitlines()
        ]
        if lines[-1]["event"] == "closed":
            break
        time.sleep(0.02)

    assert [line["event"] for line in lines] == [
        "admitted", "request", "response", "request", "response", "closed",
    ]  # fmt: skip
    assert len({line["conn"] for line in lines}) == 1
    assert lines[1]["route"] == "/groups" and lines[1]["waited_ms"] >= 0
    assert lines[2]["returned"] is True
    assert lines[3]["route"] == "/p/*"
    assert "SECRETTOKEN" not in (tmp_path / "logs" / "web-grove-connections.jsonl").read_text()
