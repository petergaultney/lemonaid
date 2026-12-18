"""The name a comment on a vault note is signed with, as the server decides it for each browser
(stand/server.py): the owner's configured name, only for a paired browser or when only the owner
can reach the stand, whatever a browser calls itself."""

import http.client
import http.server
import json
import threading
import time

import pytest

from lemonaid.stand import browser_calls, changes, server
from lemonaid.stand.pairing import codes, gate


class _Calls:
    def vault_note(self, owner, channel, vault, file):
        return {"author": owner}


def _serving(let_in, **rules):
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        server._handler(_Calls(), {}, changes.Changes(), let_in, **rules),
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def _post(port, path, body, cookie=""):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})}
    connection.request("POST", path, body=json.dumps(body), headers=headers)
    response = connection.getresponse()
    content = response.read()
    connection.close()
    return response, content


def _author(port, cookie=""):
    response, content = _post(port, "/api/vault_note", ["claude:abc", "notes", "plan"], cookie)
    assert response.status == 200
    return json.loads(content)["author"]


@pytest.fixture
def serve():
    running = []

    def start(let_in, **rules):
        httpd, port = _serving(let_in, **rules)
        running.append(httpd)
        return port

    yield start
    for httpd in running:
        httpd.shutdown()
        httpd.server_close()


def test_the_calls_that_need_it_are_handed_the_owner():
    assert browser_calls.AS_OWNER <= browser_calls.CALLS


def test_a_paired_browser_signs_as_the_owner_whatever_it_calls_itself(serve):
    port = serve(gate.Gate(frozenset({"127.0.0.1"}), pairing=True), reader_name="Ada")
    response, _ = _post(port, "/api/pair", {"code": codes.issue(time.time()).typed})
    cookie = response.getheader("Set-Cookie").split(";")[0]
    assert _author(port, cookie) == "Ada"

    for name in ("Mallory", ""):
        renamed, _ = _post(port, "/api/comment_as", [name], cookie)
        named = renamed.getheader("Set-Cookie")
        assert _author(port, f"{cookie}; {named.split(';')[0]}" if named else cookie) == "Ada"


def test_without_pairing_or_only_me_no_browser_signs(serve):
    port = serve(gate.OPEN, reader_name="Ada")
    renamed, _ = _post(port, "/api/comment_as", ["Ada"])

    assert _author(port) == ""
    assert _author(port, renamed.getheader("Set-Cookie").split(";")[0]) == ""


def test_with_only_me_the_owner_signs(serve):
    assert _author(serve(gate.OPEN, reader_name="Ada", only_me=True)) == "Ada"


def test_an_owner_without_a_configured_name_signs_nothing(serve):
    assert _author(serve(gate.OPEN, only_me=True)) == ""
