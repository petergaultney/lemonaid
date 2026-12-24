"""Comments through the stand's own server."""

import contextlib
import http.client
import http.server
import json
import re
import threading
import time

import pytest

from lemonaid.pages import state, wake
from lemonaid.pages.comments import log, web
from lemonaid.stand import changes, server
from lemonaid.stand.pairing import devices, gate

from .shared import ANCHOR, page

_ELSEWHERE = {"Host": "stand.example", "X-Forwarded-For": "192.0.2.7"}


@pytest.fixture
def told():
    return []


@pytest.fixture
def asking(tmp_path, told):
    page(tmp_path)

    @contextlib.contextmanager
    def serving(pairing, only_me=False):
        httpd = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0),
            server._handler(
                object(),
                {"grove": (b"<html>grove</html>", "text/html")},
                changes.Changes(),
                gate.Gate(pairing=pairing),
                page_commented=lambda owner, name, comment: told.append(comment),
                reader_name="Ada",
                only_me=only_me,
            ),
        )
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

        def ask(method, path, sent=None, headers=None):
            connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
            connection.request(
                method, path, sent if sent is None else json.dumps(sent), headers or _ELSEWHERE
            )
            response = connection.getresponse()
            content = response.read()
            connection.close()
            return response, content

        yield ask
        httpd.shutdown()
        httpd.server_close()

    return serving


@pytest.fixture
def ask(asking):
    with asking(pairing=True) as ask:
        yield ask


_AT = {"Origin": "null", "Content-Type": "application/json", **_ELSEWHERE}


def _page_at(rest=""):
    return f"/p/{state.token('brief-a', 'form')}/{rest}"


def _say(ask, **sent):
    sent = {"do": "comment", "file": "index.html", "body": "why?", **sent}
    response, content = ask("POST", _page_at("_lemonaid/comments"), sent, _AT)
    return response.status, content


def _pass(ask, **headers):
    content = ask("GET", _page_at(), headers={**_ELSEWHERE, **headers})[1].decode()
    return re.search(r'data-standing="(\w+)" data-pass="([^"]*)"', content).groups()


def test_a_comment_tells_the_lemon_once_and_a_poll_shows_it_once(ask, told, tmp_path):
    status, content = _say(ask, anchor={**ANCHOR, "note": "dropped"}, key="k", name="Grace")
    found = json.loads(content)
    thread = found["threads"][0]

    assert status == 200 and thread["anchor"] == ANCHOR and thread["waiting"]
    assert thread["comments"][0]["author"] == "Grace" and thread["comments"][0]["reader"] == "link"
    assert _say(ask, anchor=ANCHOR, key="k")[0] == 200
    assert told == [thread["id"]]
    again = ask("GET", _page_at(f"_lemonaid/comments?stamp={found['stamp']}"))[1]
    assert json.loads(again) == {"stamp": found["stamp"], "version": found["version"]}
    assert (
        f'data-version="{found["version"]}"'
        in ask("GET", _page_at(), headers=_ELSEWHERE)[1].decode()
    )
    assert _say(ask, do="resolve", thread=thread["id"])[0] == 200
    assert json.loads(ask("GET", _page_at("_lemonaid/comments"))[1])["threads"][0]["resolved"]


def test_text_that_cant_be_written_or_would_drive_a_terminal_is_cleaned(ask, tmp_path):
    assert _say(ask, body="a\ud800b\x1b[2Jc\r\nd")[0] == 200
    assert [r["body"] for r in log.read(page(tmp_path))] == ["a?b[2Jc\nd"]


@pytest.mark.parametrize(
    "sent",
    [
        {"file": "../../token-key"},
        {"file": "data.json"},
        {"file": None},
        {"anchor": {"quote": "x"}},
        {"anchor": {**ANCHOR, "start": True}},
        {"anchor": {**ANCHOR, "quote": "x" * 9000}},
        {"anchor": {**ANCHOR, "prefix": "x" * 900}},
        {"body": ["x"]},
        {"do": "delete"},
        {"do": "resolve", "thread": ["x"]},
    ],
)
def test_what_a_page_may_not_send(ask, told, sent):
    assert _say(ask, **sent)[0] == 400
    assert not told


def test_only_a_page_may_comment(ask):
    other = {**_AT, "Origin": "https://elsewhere.example"}
    assert ask("POST", _page_at("_lemonaid/comments"), {}, other)[0].status == 403
    preflight = ask(
        "OPTIONS", _page_at("_lemonaid/comments"), headers={**_ELSEWHERE, "Origin": "null"}
    )
    assert preflight[0].status == 204


def test_the_stand_says_who_a_reader_is_and_a_page_cant(ask, tmp_path):
    cookie = f"{gate.COOKIE}={devices.pair('phone', time.time())}"
    opened = ask("GET", "/grove", headers={**_ELSEWHERE, "Cookie": cookie})[0]
    reader = next(
        c for c in opened.headers.get_all("Set-Cookie") if c.startswith("lemonaid_reader=")
    ).split(";")[0]
    standing, given = _pass(ask, Cookie=reader)
    assert standing == "owner" and _pass(ask) == ("link", "")

    assert json.loads(_say(ask, **{"pass": given}, name="Mallory", reader="link")[1])
    assert _say(ask, reader="owner", name="Mallory")[0] == 200
    said = [(r["author"], r["reader"]) for r in log.read(page(tmp_path))]
    assert said == [("Ada", "owner"), ("Mallory", "link")]

    headers = {**_AT, "Origin": "http://stand.example", "Cookie": f"{cookie}; {reader}"}
    named = ask("POST", "/api/comment_as", ["Grace"], headers)[0].getheader("Set-Cookie")
    assert _pass(ask, Cookie=named.split(";")[0])[0] == "named"

    devices.revoke(None)
    assert _pass(ask, Cookie=reader) == ("link", "")
    assert _say(ask, **{"pass": given})[0] == 403


@pytest.mark.parametrize("pairing", [True, False])
def test_a_browser_on_this_machine_is_nobody_until_it_opens_the_stand(asking, pairing):
    with asking(pairing=pairing) as ask:
        assert _pass(ask, **{"Host": "localhost:1", "X-Forwarded-For": ""}) == ("link", "")


@pytest.mark.parametrize("pairing", [True, False])
def test_a_pass_given_as_the_only_reader_ends_with_that_setting(asking, pairing):
    with asking(pairing=pairing, only_me=True) as ask:
        standing, given = _pass(ask)
        assert standing == "owner" and _say(ask, **{"pass": given})[0] == 200
    with asking(pairing=pairing) as ask:
        assert _say(ask, **{"pass": given})[0] == 403


def test_only_html_being_shown_gets_the_script(ask):
    fetched = ask("GET", _page_at(), headers={**_ELSEWHERE, "Sec-Fetch-Dest": "empty"})[1]
    assert fetched == b"<p>The quick brown fox</p>"
    assert ask("GET", _page_at("data.json"))[1] == b"{}"
    for script in ("comments.js", "pass_prefix.js", "penciled.js"):
        response, _ = ask("GET", _page_at(f"_lemonaid/{script}"))
        assert response.status == 200 and response.getheader("Access-Control-Allow-Origin") == "*"


def test_the_lemon_hears_of_comments_with_the_users_own_instructions(tmp_path, monkeypatch):
    on = page(tmp_path)
    heard = []
    monkeypatch.setattr(wake, "tell", lambda owner, name, body: heard.append((owner, name, body)))
    new = log.add(on, "Ada", "why?", reader="owner", file="index.html", anchor=ANCHOR)[0]["id"]

    web.teller({"owner": "Do it."})("brief-a", "form", new)
    ((owner, name, body),) = heard
    assert (owner, name) == ("brief-a", "form")
    assert "> brown fox" in body and "> why?" in body and "\nDo it.\n" in body


def test_an_answer_written_during_a_read_isnt_named_before_its_thread_has_it(tmp_path, monkeypatch):
    on = page(tmp_path)
    asked = log.add(on, "Ada", "why?")[0]
    read = log.read

    def answered_after(page):
        found = read(page)
        monkeypatch.setattr(log, "read", read)
        log.add(page, "Pine", "a backfill", asked["id"], by="lemon")
        return found

    monkeypatch.setattr(log, "read", answered_after)
    first = web.get(on, "").content
    assert [c["body"] for c in first["threads"][0]["comments"]] == ["why?"]
    assert first["answer"] == ""

    then = web.get(on, f"stamp={first['stamp']}").content
    assert then["answer"] == then["threads"][0]["comments"][-1]["id"]
