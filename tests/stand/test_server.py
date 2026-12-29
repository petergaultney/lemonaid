"""The grove window's page, served over HTTP: its calls reach the window's `Api`, and a jump
opens the lemon's own page."""

import base64
import gzip
import http.client
import http.server
import json
import sqlite3
import threading
import time
import types
import urllib.error
import urllib.request

import pytest

from lemonaid import grove_name
from lemonaid.brief import pr
from lemonaid.config import BriefConfig, Config, load_config
from lemonaid.front_end import openclaw_chat
from lemonaid.grove.layout import state
from lemonaid.grove.source import blocks, live, tree_ids
from lemonaid.grove.tui.frame import Grove
from lemonaid.grove.window import api, data
from lemonaid.inbox import db
from lemonaid.stand import attachments, browser_calls, changes, notes, pages, server
from tests.grove import shared

ROOM_KEY = "agent:garden:matrix:channel:!g4rd3n:grove.example"


class _Calls:
    def data(self):
        return {"blocks": []}

    def search(self, text):
        return [text]

    def switch(self, channel):
        return f"switched to {channel}"

    def usage_cached(self):
        return None

    def block_refusal(self, digit, sides, dx, dy):
        return ""

    def name_grove(self, name, color):
        return ""

    def brief_threads(self, owner, channel):
        return {"owner": owner, "channel": channel}


@pytest.fixture
def seen():
    return changes.Changes()


@pytest.fixture
def served(seen):
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        server._handler(
            _Calls(),
            {
                "grove": (b"<html>page</html>", "text/html"),
                "lemon": (b"<html>lemon</html>", "text/html"),
                "groups": (b"<html>groups</html>", "text/html"),
                "icon.svg": (b"<svg/>", "image/svg+xml"),
            },
            seen,
        ),
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _post(url: str, args: list, headers: dict[str, str] | None = None) -> tuple[int, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(args).encode(),
        method="POST",
        headers={"Content-Type": "application/json"} if headers is None else headers,
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, None


def test_the_page_is_served_at_the_root(served):
    with urllib.request.urlopen(served + "/") as response:
        assert response.read() == b"<html>page</html>"


def test_the_page_comes_compressed_and_a_browser_that_has_it_isnt_sent_it_again(seen):
    big = server._handler(
        _Calls(), {"grove": (b"<html>" + b"lemon " * 1000 + b"</html>", "text/html")}, seen
    )
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), big)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1])
        connection.request("GET", "/", headers={"Accept-Encoding": "gzip"})
        first = connection.getresponse()
        page = gzip.decompress(first.read())
        connection.request("GET", "/", headers={"If-None-Match": first.getheader("ETag")})
        again = connection.getresponse()
        again.read()
    finally:
        httpd.shutdown()
        httpd.server_close()

    assert first.getheader("Content-Encoding") == "gzip" and page.startswith(b"<html>lemon")
    assert again.status == 304


def test_a_phone_is_sent_to_the_groups(served):
    phone = urllib.request.Request(
        served + "/", headers={"User-Agent": "Mozilla/5.0 (Android 17; Mobile)"}
    )
    with urllib.request.urlopen(phone) as response:
        assert (response.url, response.read()) == (served + "/groups", b"<html>groups</html>")

    with urllib.request.urlopen(served + "/grove") as response:
        assert response.read() == b"<html>page</html>"


def test_the_icon_is_served_as_an_image(served):
    with urllib.request.urlopen(served + "/icon.svg") as response:
        assert (response.headers["Content-Type"], response.read()) == ("image/svg+xml", b"<svg/>")


def test_api_calls_reach_the_window_api(served):
    assert _post(served + "/api/data", []) == (200, {"blocks": []})
    assert _post(served + "/api/search", ["barn"]) == (200, ["barn"])


@pytest.mark.parametrize(("only_me", "owner"), [(False, ""), (True, "Ada")])
def test_an_owners_call_is_made_as_the_owner_only_when_the_browser_is_trusted(seen, only_me, owner):
    handler = server._handler(_Calls(), {}, seen, reader_name="Ada", only_me=only_me)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{httpd.server_address[1]}/api/brief_threads"
        assert _post(url, ["claude:abc"]) == (200, {"owner": owner, "channel": "claude:abc"})
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_cold_usage_cache_answers_null(served):
    assert _post(served + "/api/usage_cached", []) == (200, None)


def test_a_call_from_the_pages_own_origin_is_answered(served):
    origin = {"Content-Type": "application/json", "Origin": served}

    assert _post(served + "/api/data", [], origin) == (200, {"blocks": []})


def test_a_call_from_another_site_is_refused(served):
    foreign = {"Content-Type": "application/json", "Origin": "http://unrelated.example"}

    assert _post(served + "/api/data", [], foreign)[0] == 403


def test_a_form_style_post_is_refused(served):
    assert _post(served + "/api/data", [], {"Content-Type": "text/plain"})[0] == 403


def test_only_the_calls_named_for_browsers_are_served(served):
    assert _post(served + "/api/__init__", [])[0] == 404
    assert _post(served + "/api/nothing", [])[0] == 404
    assert _post(served + "/api/open_link", ["https://example.com"])[0] == 404
    assert _post(served + "/api/drag", [])[0] == 404


def test_the_lemon_page_is_served_with_its_query(served):
    with urllib.request.urlopen(served + "/lemon?channel=claude%3Aabc") as response:
        assert response.read() == b"<html>lemon</html>"


def test_a_browser_on_the_server_may_switch_its_terminal(served):
    assert _post(served + "/api/switch", ["claude:abc"]) == (200, "switched to claude:abc")


def test_a_browser_elsewhere_may_not_switch_the_servers_terminal(served, monkeypatch):
    monkeypatch.setattr(server, "_LOOPBACK", frozenset())

    assert _post(served + "/api/switch", ["claude:abc"])[0] == 403


def test_a_browser_behind_a_proxy_on_this_machine_may_not_switch_its_terminal(served):
    json_from = {"Content-Type": "application/json"}
    proxied = {**json_from, "X-Forwarded-For": "100.64.0.2"}
    claimed = {
        **json_from,
        "X-Forwarded-For": "127.0.0.1, 100.64.0.2",
    }  # the browser sent the first

    assert _post(served + "/api/switch", ["claude:abc"], proxied)[0] == 403
    assert _post(served + "/api/switch", ["claude:abc"], claimed)[0] == 403
    assert _post(served + "/api/name_grove", ["Ada", ""], claimed)[0] == 403


def test_a_jump_opens_the_lemons_page():
    with db.connect() as conn:
        db.register_working(
            conn,
            f"openclaw:{ROOM_KEY}",
            "",
            name="garden",
            metadata={"session_key": ROOM_KEY},
            switch_source=openclaw_chat.NAME,
        )
    window = dict.fromkeys(("hide", "refresh", "leave", "stick", "drag", "home"), lambda: None)
    calls = browser_calls.WebApi(api.Shared(Config()), pr.no_state, {}, **window)

    assert calls.jump(f"openclaw:{ROOM_KEY}") == {"lemon": f"openclaw:{ROOM_KEY}"}
    assert calls.jump("claude:missing") == "No live lemon on claude:missing"
    assert calls.lemon("claude:missing") == {"error": "No live lemon on claude:missing"}


def test_a_bookmark_is_not_jumped_to_from_a_phone():
    window = dict.fromkeys(("hide", "refresh", "leave", "stick", "drag", "home"), lambda: None)
    calls = browser_calls.WebApi(api.Shared(Config()), pr.no_state, {}, **window)

    assert "jump to it from the inbox or grove" in calls.jump("mark:abc")


def test_an_open_page_hears_each_change(served, seen):
    with urllib.request.urlopen(served + "/api/changes", timeout=5) as stream:
        assert stream.headers["Content-Type"] == "text/event-stream"
        assert stream.readline() == b"retry: 1000\n"
        seen.saw({"blocks": [1]})
        assert [stream.readline(), stream.readline(), stream.readline()] == [
            b"\n",
            b"data: 1\n",
            b"\n",
        ]


def test_streams_past_a_clients_few_are_turned_away_and_its_calls_still_answer(served):
    streams = [urllib.request.urlopen(served + "/api/changes", timeout=5) for _ in range(3)]
    try:
        assert [stream.status for stream in streams] == [200, 200, 204]
        assert _post(served + "/api/search", ["barn"]) == (200, ["barn"])
    finally:
        for stream in streams:
            stream.close()


def test_each_browser_behind_a_proxy_on_this_machine_gets_its_own_streams(served):
    def stream(browser: str) -> http.client.HTTPResponse:
        request = urllib.request.Request(
            served + "/api/changes", headers={"X-Forwarded-For": browser}
        )
        return urllib.request.urlopen(request, timeout=5)

    streams = [stream(browser) for browser in ("100.64.0.1",) * 3 + ("100.64.0.2",)]
    try:
        assert [each.status for each in streams] == [200, 200, 204, 200]
    finally:
        for each in streams:
            each.close()


def test_a_lemons_page_gets_a_stream_of_its_own_changes(served):
    stream = urllib.request.urlopen(served + "/api/talk-changes?channel=claude%3Agone", timeout=5)
    try:
        assert stream.status == 200
        assert stream.headers.get_content_type() == "text/event-stream"
        assert stream.readline() == b"retry: 1000\n"
    finally:
        stream.close()


def test_a_stream_a_page_closes_frees_its_place(served):
    kept = urllib.request.urlopen(served + "/api/changes", timeout=5)
    urllib.request.urlopen(served + "/api/changes", timeout=5).close()
    time.sleep(2 * changes.CHECK_SECONDS)
    try:
        with urllib.request.urlopen(served + "/api/changes", timeout=5) as again:
            assert again.status == 200
    finally:
        kept.close()


def test_a_pages_calls_share_one_connection_even_after_a_refusal(served):
    connection = http.client.HTTPConnection(served.removeprefix("http://"), timeout=5)
    headers = {"Content-Type": "application/json"}
    answers = []
    for path in ("/api/nothing", "/api/search", "/api/search"):
        connection.request("POST", path, body=json.dumps(["barn"]), headers=headers)
        response = connection.getresponse()
        answers.append((response.status, response.read(), response.will_close))
    connection.close()

    assert answers == [
        (404, b"not found", False),
        (200, b'["barn"]', False),
        (200, b'["barn"]', False),
    ]


def _noted() -> list[dict]:
    found = notes.path()
    return [json.loads(line) for line in found.read_text().splitlines()] if found.exists() else []


def test_a_pages_notes_go_to_the_log(served):
    request = urllib.request.Request(
        served + "/api/note",
        data=json.dumps([{"what": "load", "w": 412, "h": 915, "touch": True}]).encode(),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        assert response.status == 204

    (noted,) = _noted()
    assert (noted["kind"], noted["what"], noted["w"], noted["client"]) == (
        "page",
        "load",
        412,
        "127.0.0.1",
    )


def test_the_log_leaves_out_routine_polls(served):
    _post(served + "/api/data", [])
    _post(served + "/api/block_refusal", ["2", [], 1, 0])
    _post(served + "/api/name_grove", ["north", "green"])

    assert [n["call"] for n in _noted()] == ["name_grove"]


def test_a_browsers_zoom_is_not_the_servers_to_keep(served):
    assert _post(served + "/api/keep", [{"views": {}}])[0] == 404
    assert _post(served + "/api/settings", [])[0] == 404
    assert _post(served + "/api/keep_zoom", ["", {}])[0] == 404


def test_a_phones_page_edits_a_lemon_it_knows_only_by_its_channel(monkeypatch):
    with db.connect() as conn:
        for name in ("first", "second", "hidden"):  # the grove shows only the first two
            db.add(conn, f"claude:{name}", "a message", name, {"tty": f"/dev/ttys5{name}"})
    two = shared.tree("s", shared.lemon("claude:first"), shared.lemon("claude:second"))
    monkeypatch.setattr(blocks, "blocks", lambda *_args, **_kw: (shared.block("a", "1", two),))
    state.save(
        {"version": state.VERSION} | shared.stream_saved({"a": shared.plot_data(2, 2, 60, 14)})
    )
    live.fresh(load_config(), None)
    refreshed: list[int] = []
    window = dict.fromkeys(("hide", "leave", "stick", "drag", "home"), lambda: None)
    loading = browser_calls.WebApi(
        api.Shared(Config()), pr.no_state, {}, refresh=lambda: None, **window
    )
    calls = browser_calls.WebApi(
        api.Shared(Config(), grove=data.load(load_config())),
        pr.no_state,
        {},
        refresh=lambda: refreshed.append(1),
        **window,
    )

    assert {
        "lemon_edit",
        "lemon_edit_info",
    } <= browser_calls.CALLS and "pin" not in browser_calls.CALLS
    pinned = {"said": "pinned 1 lemon", "gone": False}
    assert calls.lemon_edit("pin", "claude:second", "") == pinned
    assert calls.lemon_edit("pin", "claude:first", "") == pinned
    assert calls.pins() == ["claude:second", "claude:first"]
    assert calls.lemon_edit_info("snooze", "claude:first")["presets"]
    assert calls.lemon_edit("archive", "claude:first", "") == {
        "said": "archived 1 lemon",
        "gone": True,
    }
    assert calls.lemon_edit("archive", "claude:hidden", "") == {
        "said": "the grove doesn't show that lemon",
        "gone": False,
    }
    assert loading.lemon_edit_info("rename", "claude:first") == {"problem": "the grove is loading"}
    assert refreshed == [1, 1, 1]  # each edit the grove shows


def test_a_page_asks_which_vaults_the_servers_links_open(tmp_path):
    config = Config(brief=BriefConfig(vaults=(tmp_path / "trove", tmp_path / "work")))
    window = dict.fromkeys(("hide", "leave", "stick", "drag", "refresh", "home"), lambda: None)
    calls = browser_calls.WebApi(api.Shared(config), pr.no_state, {}, **window)

    assert calls.vaults() == ["trove", "work"]
    assert "vaults" in browser_calls.CALLS


def test_a_page_attaches_and_removes_files():
    window = dict.fromkeys(("hide", "leave", "stick", "drag", "refresh", "home"), lambda: None)
    calls = browser_calls.WebApi(api.Shared(Config()), pr.no_state, {}, **window)

    saved = calls.attach("a.txt", "text/plain", "aGk=")
    assert isinstance(saved, dict) and saved["size"] == 2
    assert calls.detach(saved["id"]) == ""
    assert {"attach", "detach", "say"} <= browser_calls.CALLS


def test_a_call_larger_than_any_attachment_is_refused_unread(served, monkeypatch):
    monkeypatch.setattr(server, "_MAX_CALL_BYTES", 100)

    assert _post(f"{served}/api/search", ["x" * 200])[0] == 413
    assert _post(f"{served}/api/search", ["barn"]) == (200, ["barn"])


def test_a_page_turns_push_notifications_on_through_named_calls():
    assert {
        "push_device",
        "push_key",
        "push_subscribe",
        "push_test",
        "push_unsubscribe",
        "read",
    } <= browser_calls.CALLS


def test_opening_a_lemons_page_reads_the_news_it_drew_and_no_later():
    with db.connect() as conn:
        db.add(conn, "claude:ada", "done with the fix", "ada", {})
        drawn = db.get_by_channel(conn, "claude:ada").created_at
    window = dict.fromkeys(("hide", "leave", "stick", "drag", "refresh", "home"), lambda: None)
    calls = browser_calls.WebApi(api.Shared(Config()), pr.no_state, {}, **window)

    calls.read("claude:ada", drawn - 1)  # it reported again after the page drew
    with db.connect() as conn:
        assert db.get_by_channel(conn, "claude:ada", unread_only=False).is_unread

    calls.read("claude:ada", drawn)
    calls.read("claude:nobody", drawn)
    with db.connect() as conn:
        assert db.get_by_channel(conn, "claude:ada", unread_only=False).is_read


def test_renaming_the_grove_saves_it_and_serves_its_pages_anew():
    window = dict.fromkeys(("hide", "leave", "stick", "drag", "refresh", "home"), lambda: None)
    served = pages.served(Config().stand, pages.Grove())
    calls = browser_calls.WebApi(api.Shared(Config()), pr.no_state, served, **window)

    assert calls.name_grove("Ada's grove", "#2e7d5b") == ""
    assert grove_name.current() == grove_name.GroveName("Ada's grove", "#2e7d5b")
    assert b'"name": "Ada\'s grove"' in served["manifest.webmanifest"][0]
    assert calls.data() is None or calls.data()["named"]["name"] == "Ada's grove"
    assert calls.name_grove("Ada", "blue") == "'blue' is not a color like #2e7d5b"
    assert "name_grove" in browser_calls.CALLS


def test_a_name_given_from_another_view_reaches_the_pages_with_the_next_load(monkeypatch):
    served = pages.served(Config().stand, pages.Grove())
    shared, seen = api.Shared(Config()), changes.Changes()
    shared.reload = lambda: Grove((), None, {})
    monkeypatch.setattr(server.data, "shown", lambda _grove: {})
    with db.connect() as conn:
        grove_name.save(conn, "Ada's grove", "#2e7d5b")

    server._reload(shared, seen, types.SimpleNamespace(saw=lambda _grove: None), served)

    assert shared.named == grove_name.GroveName("Ada's grove", "#2e7d5b")
    assert b'"name": "Ada\'s grove"' in served["manifest.webmanifest"][0]


def test_only_a_browser_on_this_machine_may_name_the_grove(served, monkeypatch):
    assert _post(served + "/api/name_grove", ["Ada", ""]) == (200, "")
    proxied = {"X-Forwarded-For": "100.64.0.2"}  # `tailscale serve` connects from loopback
    assert _post(served + "/api/name_grove", ["Ada", ""], proxied)[0] == 403
    monkeypatch.setattr(server, "_LOOPBACK", frozenset())
    assert _post(served + "/api/name_grove", ["Ada", ""])[0] == 403


def test_a_saved_name_that_looks_like_markup_cannot_end_a_pages_script():
    window = dict.fromkeys(("hide", "leave", "stick", "drag", "refresh", "home"), lambda: None)
    served = pages.served(Config().stand, pages.Grove())
    calls = browser_calls.WebApi(api.Shared(Config()), pr.no_state, served, **window)

    assert calls.name_grove("</script><script>globalThis.injected=1</script>", "") == ""
    assert b"\\u003c/script>\\u003cscript>globalThis.injected=1" in served["grove"][0]
    for path, (body, kind) in served.items():
        if kind.startswith("text/html"):
            assert b"</script><script>globalThis" not in body, path


def test_an_attachment_is_served_by_its_id_and_name(served):
    saved = attachments.save("a.png", "image/png", base64.b64encode(b"png").decode())

    with urllib.request.urlopen(f"{served}/attachments/{saved['id']}/a.png") as response:
        assert response.read() == b"png"
        assert response.headers["Content-Type"] == "image/png"

    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(f"{served}/attachments/{saved['id']}/.mime")

    assert refused.value.code == 404


def test_a_load_whose_tree_ids_cant_be_saved_still_reaches_the_pages_and_push(monkeypatch):
    def refused(*_args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(tree_ids, "_record", refused)
    monkeypatch.setattr(server.data, "shown", lambda _grove: {})
    shared, saw, told = api.Shared(Config()), [], []
    shared.reload = lambda: Grove((), None, {})

    server._reload(
        shared,
        types.SimpleNamespace(saw=saw.append),
        types.SimpleNamespace(saw=told.append),
        pages.served(Config().stand, pages.Grove()),
    )

    assert (len(saw), told) == (1, [shared.grove])
