"""The server's gate: only paired browsers, from the local network, to the server's own names."""

import http.client
import http.server
import ipaddress
import json
import threading
import time

import pytest

from lemonaid import stand_config
from lemonaid.stand import browser_calls, changes, pages, server
from lemonaid.stand.pairing import codes, devices, gate


class _Calls:
    def data(self):
        return {"blocks": []}

    def push_subscribe(self, subscription):
        return "on"

    def push_device(self, endpoint):
        return endpoint.endswith("/kept")


def _serving(let_in_for):
    """A server on loopback whose gate *let_in_for* makes from its port."""
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = server._handler(
        _Calls(),
        {
            "grove": (b"<html>page</html>", "text/html"),
            "pair": (b"<html>pair</html>", "text/html"),
            **{
                path: (b"open " + path.encode(), "text/plain")
                for path in gate.OPEN_PATHS - {"pair", "api/pair"}
            },
        },
        changes.Changes(),
        let_in_for(port),
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


@pytest.fixture
def lan_gate():
    def at(port: int) -> gate.Gate:
        return gate.Gate(
            frozenset({"127.0.0.1", "grove-host.local"}),
            ipaddress.IPv4Network("127.0.0.0/8"),
            pairing=True,
        )

    httpd, port = _serving(at)
    yield port
    httpd.shutdown()
    httpd.server_close()


def _ask(port, method, path, body=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    sent = {"Content-Type": "application/json", **(headers or {})}
    connection.request(
        method, path, body=json.dumps(body) if body is not None else None, headers=sent
    )
    response = connection.getresponse()
    content = response.read()
    connection.close()
    return response, content


def _paired(port) -> str:
    issued = codes.issue(time.time())
    response, _ = _ask(port, "POST", "/api/pair", {"code": issued.typed})
    assert response.status == 200
    return response.getheader("Set-Cookie").split(";")[0]


def test_an_unpaired_browser_is_sent_to_pair_and_its_calls_are_refused(lan_gate):
    page, _ = _ask(lan_gate, "GET", "/", headers={"Sec-Fetch-Site": "none"})
    call, _ = _ask(lan_gate, "POST", "/api/data", [])
    pair, content = _ask(lan_gate, "GET", "/pair")

    assert (page.status, page.getheader("Location")) == (302, "/pair")
    assert call.status == 401
    assert (pair.status, content) == (200, b"<html>pair</html>")


def test_another_sites_link_is_asked_again_from_the_grove_itself_to_carry_the_cookie(lan_gate):
    navigated = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"}
    hop, content = _ask(lan_gate, "GET", "/groups", headers=navigated)
    again, _ = _ask(
        lan_gate, "GET", "/groups", headers={**navigated, "Sec-Fetch-Site": "same-origin"}
    )
    framed, _ = _ask(lan_gate, "GET", "/groups", headers={**navigated, "Sec-Fetch-Mode": "no-cors"})
    paired, page = _ask(
        lan_gate, "GET", "/grove", headers={**navigated, "Cookie": _paired(lan_gate)}
    )

    assert (hop.status, content) == (200, gate.HOP)
    assert hop.getheader("Lemonaid-Hop") == "1"
    assert (again.status, again.getheader("Location")) == (302, "/pair")
    assert framed.status == 302
    assert (paired.status, page) == (200, b"<html>page</html>")


def test_over_plain_http_a_page_without_the_cookie_hops_once_then_pairs(lan_gate):
    hop, content = _ask(lan_gate, "GET", "/groups")
    marked = hop.getheader("Set-Cookie")
    again, _ = _ask(lan_gate, "GET", "/groups", headers={"Cookie": marked.split(";")[0]})
    paired, page = _ask(lan_gate, "GET", "/grove", headers={"Cookie": _paired(lan_gate)})

    assert (hop.status, content) == (200, gate.HOP)
    assert hop.getheader("Lemonaid-Hop") == "1"
    assert {"HttpOnly", "SameSite=Strict"} <= set(marked.split("; "))
    assert (again.status, again.getheader("Location")) == (302, "/pair")
    assert "Max-Age=0" in again.getheader("Set-Cookie")
    assert (paired.status, page) == (200, b"<html>page</html>")


def test_the_pending_code_pairs_a_browser_with_a_strict_lasting_cookie(lan_gate):
    issued = codes.issue(time.time())
    response, content = _ask(
        lan_gate,
        "POST",
        "/api/pair",
        {"code": issued.long},
        {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0) Version/19.0 Mobile Safari/604.1"},
    )
    flags = response.getheader("Set-Cookie").split("; ")

    assert json.loads(content) == {"paired": "iPhone Safari"}
    assert {"HttpOnly", "SameSite=Strict", f"Max-Age={devices.LASTS_SECONDS}"} <= set(flags)
    assert "Secure" not in flags
    assert response.getheader("Referrer-Policy") == "no-referrer"


def test_an_unpaired_browser_may_fetch_the_manifest_and_icons_but_nothing_else(lan_gate):
    for path in gate.OPEN_PATHS - {"pair", "api/pair"}:
        response, content = _ask(lan_gate, "GET", f"/{path}")

        assert (response.status, content) == (200, b"open " + path.encode())
    page, _ = _ask(lan_gate, "GET", "/", headers={"Sec-Fetch-Site": "none"})
    other, _ = _ask(lan_gate, "GET", "/sw.js", headers={"Sec-Fetch-Site": "none"})

    assert (page.status, other.status) == (302, 302)


def test_every_icon_and_the_manifest_the_pages_serve_is_open_to_an_unpaired_browser():
    shown = pages.served(stand_config.StandConfig(), pages.Grove(name="Grove"))
    linked = {path for path in shown if path.endswith((".png", ".svg", ".webmanifest"))}

    assert linked - {"badge.png"} == gate.OPEN_PATHS - {"pair", "api/pair"}


def test_a_paired_browser_reaches_the_grove(lan_gate):
    cookie = _paired(lan_gate)
    page, content = _ask(lan_gate, "GET", "/", headers={"Cookie": cookie})
    call, answer = _ask(lan_gate, "POST", "/api/data", [], {"Cookie": cookie})

    assert (page.status, content) == (200, b"<html>page</html>")
    assert page.getheader("Cache-Control") == "no-store"
    assert (call.status, json.loads(answer)) == (200, {"blocks": []})


def test_a_code_pairs_only_once(lan_gate):
    issued = codes.issue(time.time())
    _ask(lan_gate, "POST", "/api/pair", {"code": issued.typed})

    assert _ask(lan_gate, "POST", "/api/pair", {"code": issued.typed})[0].status == 403


def test_a_revoked_browser_is_refused(lan_gate):
    cookie = _paired(lan_gate)
    devices.revoke(None)

    assert _ask(lan_gate, "POST", "/api/data", [], {"Cookie": cookie})[0].status == 401


def test_a_page_on_a_name_rebound_to_this_address_is_refused(lan_gate):
    cookie = _paired(lan_gate)
    rebound = {"Host": f"attacker.example:{lan_gate}", "Cookie": cookie}

    assert _ask(lan_gate, "GET", "/", headers=rebound)[0].status == 403
    assert _ask(lan_gate, "GET", "/pair", headers=rebound)[0].status == 403
    local = {"Host": f"GROVE-HOST.local:{lan_gate}", "Cookie": cookie}
    assert _ask(lan_gate, "GET", "/", headers=local)[0].status == 200


def test_an_unpaired_call_is_refused_before_its_body_is_read(lan_gate):
    connection = http.client.HTTPConnection("127.0.0.1", lan_gate, timeout=5)
    connection.putrequest("POST", "/api/data")
    connection.putheader("Content-Type", "application/json")
    connection.putheader("Content-Length", "100000")
    connection.endheaders()  # and no body: answering waits for none
    response = connection.getresponse()

    assert (response.status, response.getheader("Connection")) == (401, "close")
    connection.close()


def test_a_browser_outside_the_subnet_is_refused():
    httpd, port = _serving(
        lambda port: gate.Gate(network=ipaddress.IPv4Network("10.99.0.0/16"), pairing=True)
    )
    try:
        assert _ask(port, "GET", "/pair")[0].status == 403
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_server_over_https_marks_its_cookie_secure():
    httpd, port = _serving(lambda port: gate.Gate(pairing=True, secure=True))
    try:
        issued = codes.issue(time.time())
        response, _ = _ask(port, "POST", "/api/pair", {"code": issued.typed})
        assert "Secure" in response.getheader("Set-Cookie").split("; ")
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_without_pairing_the_server_answers_as_before():
    httpd, port = _serving(lambda port: gate.OPEN)
    try:
        assert _ask(port, "GET", "/")[0].status == 200
        assert _ask(port, "POST", "/api/pair", {"code": "BBBB-BBBB"})[0].status == 404
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_devices_label_comes_from_its_browser():
    android = "Mozilla/5.0 (Linux; Android 17; Pixel) AppleWebKit Chrome/140.0 Mobile Safari/537.36"
    mac = "Mozilla/5.0 (Macintosh; Intel Mac OS X 15_0) Gecko/20100101 Firefox/145.0"

    assert (gate.label(android), gate.label(mac), gate.label("")) == (
        "Android Chrome",
        "Mac Firefox",
        "a browser",
    )


def test_push_turned_on_by_a_paired_browser_stops_when_it_is_revoked(lan_gate):
    cookie = _paired(lan_gate)
    subscription = {"endpoint": "https://push.example/phone", "keys": {}}
    _ask(lan_gate, "POST", "/api/push_subscribe", [subscription], {"Cookie": cookie})

    assert devices.pushable(time.time()) == {"https://push.example/phone"}
    devices.revoke(None)
    assert devices.pushable(time.time()) == set()


def test_a_browser_paired_to_last_longer_keeps_its_cookie_that_long(lan_gate):
    issued = codes.issue(time.time(), lasts=30 * 86400.0)
    response, _ = _ask(lan_gate, "POST", "/api/pair", {"code": issued.typed})

    assert "Max-Age=2592000" in response.getheader("Set-Cookie").split("; ")


def test_push_turned_on_before_pairing_is_linked_when_the_page_checks_it(lan_gate):
    cookie = _paired(lan_gate)
    _ask(lan_gate, "POST", "/api/push_device", ["https://push.example/kept"], {"Cookie": cookie})
    _ask(lan_gate, "POST", "/api/push_device", ["https://push.example/gone"], {"Cookie": cookie})

    assert devices.pushable(time.time()) == {"https://push.example/kept"}


def test_an_unpaired_browser_is_sent_to_pair_with_the_lemon_it_asked_for():
    assert gate.pairing_page("lemon", "channel=codex%3Am2&x=1") == "/pair?channel=codex%3Am2"
    assert gate.pairing_page("lemon", "") == gate.pairing_page("grove", "channel=a") == "/pair"
    assert "\r" not in gate.pairing_page("lemon", "channel=a%0D%0AX: y")


def test_a_view_only_device_gets_the_grove_and_its_changes_and_nothing_else(lan_gate):
    issued = codes.issue(time.time(), view_only=True)
    paired, _ = _ask(lan_gate, "POST", "/api/pair", {"code": issued.typed})
    cookie = {"Cookie": paired.getheader("Set-Cookie").split(";")[0]}

    data, content = _ask(lan_gate, "POST", "/api/data", [], cookie)
    assert (data.status, json.loads(content)) == (200, {"blocks": []})
    stream = http.client.HTTPConnection("127.0.0.1", lan_gate, timeout=5)
    stream.request("GET", "/api/changes", headers=cookie)
    assert stream.getresponse().status == 200
    stream.close()

    calls = {*browser_calls.CALLS, "note", "comment_as"} - {"data"}
    refused = {("POST", f"/api/{name}") for name in calls} | {
        ("GET", path)
        for path in ("/", "/grove", "/groups", "/lemon", "/settings", "/sw.js", "/attachment/a")
    }
    refused |= {("GET", "/api/talk-changes?channel=claude:a"), ("GET", "/sent/a")}
    for method, path in refused:
        response, said = _ask(lan_gate, method, path, [] if method == "POST" else None, cookie)
        assert (response.status, said) == (403, gate.VIEW_ONLY_SAID), (method, path)
