"""A lemon's pages under `/p/<token>/`: sandboxed, let past pairing by their token, and able to
save only to their own store."""

import http.client
import http.server
import threading

import pytest

from lemonaid.pages import sandbox, state, store
from lemonaid.stand import changes, server
from lemonaid.stand.pairing import gate


@pytest.fixture
def page(tmp_path):
    source = tmp_path / "page"
    (source / "lib").mkdir(parents=True)
    (source / "index.html").write_text("<title>Form</title><p>form</p>")
    (source / "lib" / "data.json").write_text('{"n": 1}')
    return store.add("brief-a", "form", source)[0]


@pytest.fixture
def woken():
    return []


@pytest.fixture
def port(woken):
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        server._handler(
            object(),
            {"grove": (b"<html>grove</html>", "text/html")},
            changes.Changes(),
            gate.Gate(pairing=True),
            page_cdns=["https://cdn.example"],
            page_saved=lambda owner, name, key: woken.append((owner, name, key)),
        ),
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


def _ask(port, method, path, body=b"", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request(method, path, body=body or None, headers=headers or {})
    response = connection.getresponse()
    content = response.read()
    connection.close()
    return response, content


def _at(page, rest=""):
    return f"/p/{state.token(page.owner, page.name)}/{rest}"


def test_a_page_is_served_sandboxed_to_an_unpaired_browser_by_its_token(port, page):
    response, content = _ask(port, "GET", _at(page))
    policy = response.getheader("Content-Security-Policy")

    assert response.status == 200 and content.startswith(b"<title>Form")
    assert policy.startswith("sandbox allow-scripts allow-downloads;")
    assert "script-src 'self' 'unsafe-inline' https://cdn.example" in policy
    assert response.getheader("X-Content-Type-Options") == "nosniff"
    assert _ask(port, "GET", _at(page, "lib/data.json"))[1] == b'{"n": 1}'
    assert _ask(port, "GET", _at(page, "_lemonaid/page.js"))[1].startswith(b"// A lemon page")
    assert b"grove" not in _ask(port, "GET", "/")[1]  # the grove itself still wants pairing
    assert (
        _ask(port, "POST", "/api/look", b"[]", {"Content-Type": "application/json"})[0].status
        == 401
    )


@pytest.mark.parametrize(
    ("host", "secure", "allowed"),
    [
        ("stand.example:8770", False, "connect-src 'self' http://stand.example:8770;"),
        ("stand.example", True, "connect-src 'self' https://stand.example;"),
        ("[fd7a::1]:8770", False, "connect-src 'self';"),
        ("stand.example:1; script-src *", False, "connect-src 'self';"),
        ("", False, "connect-src 'self';"),
    ],
)
def test_a_page_may_fetch_from_the_address_it_was_asked_for_at(host, secure, allowed):
    policy = sandbox.policy([], host, secure)

    assert allowed in policy
    assert policy.count("script-src") == 1


@pytest.mark.parametrize(
    ("forwarded", "address"),
    [
        ({}, "http://stand.example:8443"),
        ({"X-Forwarded-Proto": "https"}, "https://stand.example:8443"),
    ],
)
def test_the_policy_names_the_address_the_browser_used(port, page, forwarded, address):
    response, _ = _ask(port, "GET", _at(page), headers={"Host": "stand.example:8443", **forwarded})

    assert f" {address};" in response.getheader("Content-Security-Policy")


def test_a_wrong_token_or_a_path_out_of_the_page_finds_nothing(port, page):
    assert _ask(port, "GET", "/p/0123456789abcdef/")[0].status == 404
    assert _ask(port, "GET", _at(page, "..%2f..%2ftoken-key"))[0].status == 404


def test_a_page_saves_to_its_store_and_may_wake_its_lemon(port, page, woken):
    asked, _ = _ask(
        port, "OPTIONS", _at(page, "_lemonaid/state/choice"), headers={"Origin": "null"}
    )
    assert asked.status == 204
    assert asked.getheader("Access-Control-Allow-Origin") == "null"

    sent = {"Origin": "null", "Content-Type": "application/json"}
    saved, _ = _ask(port, "POST", _at(page, "_lemonaid/state/choice?notify=1"), b'{"a": 1}', sent)
    assert saved.status == 200
    assert state.load(page, "choice") == {"a": 1}
    assert woken == [("brief-a", "form", "choice")]
    assert _ask(port, "GET", _at(page, "_lemonaid/state/choice"))[1] == b'{"a": 1}'


def test_only_a_sandboxed_page_saves_and_nothing_else_is_preflighted(port, page):
    elsewhere = {"Origin": "https://other.example", "Content-Type": "application/json"}
    form = {"Origin": "null", "Content-Type": "application/x-www-form-urlencoded"}

    assert _ask(port, "POST", _at(page, "_lemonaid/state/k"), b"1", elsewhere)[0].status == 403
    assert _ask(port, "POST", _at(page, "_lemonaid/state/k"), b"1", form)[0].status == 403
    assert _ask(port, "OPTIONS", "/api/say", headers={"Origin": "null"})[0].status == 401
    assert _ask(port, "POST", _at(page, "index.html"), b"1", {**form, **elsewhere})[0].status == 404
    assert state.everything(page) == {}


def test_a_pages_token_reads_no_other_pages_store_and_no_file_outside_it(port, page, tmp_path):
    source = tmp_path / "other.html"
    source.write_text("<p/>")
    other = store.add("brief-b", "private", source)[0]
    assert state.save(other, "secret", b'{"secret": "theirs"}') == ""
    assert state.save(page, "mine", b"1") == ""

    for key in (
        "..%2f..%2fbrief-b%2fprivate.state%2fsecret",
        "..%2fform.state%2fmine",
        "%2fetc%2fhosts",
        "mine%0a",
    ):
        response, content = _ask(port, "GET", _at(page, f"_lemonaid/state/{key}"))
        assert response.status == 404 and b"theirs" not in content
    assert _ask(port, "GET", _at(page, "_lemonaid/state/mine"))[1] == b"1"
