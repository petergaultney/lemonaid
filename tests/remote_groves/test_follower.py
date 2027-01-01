import http.server
import threading
import time

import pytest

from lemonaid.remote_groves import connections, follower, snapshots, stand_client
from lemonaid.stand import changes
from lemonaid.stand.pairing import codes, devices, gate
from tests.grove.shared import block, lemon, tree
from tests.remote_groves import shared

PAIRING = gate.Gate(pairing=True)


def _until(true, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < deadline
        time.sleep(0.01)


def _names() -> list[str]:
    return [
        lemon.brief_id
        for remote in snapshots.read()
        for block in remote.grove.blocks
        for tree in block.trees
        for lemon in tree.lemons
    ]


def test_a_change_on_the_stand_reaches_the_snapshot(monkeypatch):
    calls, seen = shared.Calls(shared.grove(monkeypatch)), changes.Changes()
    more = shared.grove(
        monkeypatch,
        (*shared.garden(), block("new", "3", tree("fig", lemon("claude:f", "FigTree")))),
    )
    with shared.stand(calls, seen) as url:
        connection = connections.save(url, "Orchard", "")
        stop = threading.Event()
        thread = threading.Thread(target=follower.follow_once, args=(connection, stop), daemon=True)
        thread.start()
        _until(lambda: _names() == ["MintLeaf", "SageWise", "BeetRoot"])
        _until(lambda: sum(seen._open.values()) == 1)

        calls.grove = more
        seen.saw("more")

        _until(lambda: "FigTree" in _names())
        stop.set()
        seen.saw("stopped")
        thread.join(5)


@pytest.mark.parametrize("view_only", [False, True])
def test_a_code_from_stand_pair_connects_once_and_the_cookie_after(monkeypatch, view_only):
    calls = shared.Calls(shared.grove(monkeypatch))
    code = codes.issue(time.time(), "maple", view_only=view_only).typed
    with shared.stand(calls, changes.Changes(), PAIRING) as url:
        with pytest.raises(stand_client.Unpaired):
            stand_client.grove(connections.Connection("", url, ""))

        cookie = stand_client.pair(url, code)

        connection = connections.Connection("", url, "", cookie)
        assert len(stand_client.grove(connection)["blocks"]) == 2
        next(stand_client.signs(connection))
        with pytest.raises(stand_client.Refused, match="wrong or has expired"):
            stand_client.pair(url, code)
        devices.revoke(None)
        with pytest.raises(stand_client.Unpaired):
            stand_client.grove(connections.Connection("", url, "", cookie))


def test_the_service_follows_what_is_connected_and_says_when_it_is_lost(monkeypatch):
    calls, seen = shared.Calls(shared.grove(monkeypatch)), changes.Changes()
    monkeypatch.setattr(follower, "_CHECK_SECONDS", 0.0)
    monkeypatch.setattr(follower, "_POLL_SECONDS", 0.01)
    service, quitting = follower.service(), threading.Event()
    assert service.tick(quitting) == 0
    with shared.stand(calls, seen) as url:
        connection = connections.save(url, "Orchard", "")
        service.tick(quitting)
        _until(lambda: len(_names()) == 3)
        _until(lambda: snapshots.problem(connection, time.time()) == "")  # saved after the grove
        monkeypatch.setattr(
            stand_client,
            "grove",
            lambda _connection: (_ for _ in ()).throw(stand_client.Refused("gone")),
        )
        seen.saw("changed")
        _until(lambda: snapshots.problem(connection, time.time()) == "gone")

    assert len(_names()) == 3
    connections.remove(connection)
    service.tick(quitting)
    service.join()
    assert snapshots.read() == []


def test_a_change_while_the_grove_is_being_fetched_is_not_missed(monkeypatch):
    calls, seen = shared.Calls(shared.grove(monkeypatch)), changes.Changes()
    more = shared.grove(
        monkeypatch,
        (*shared.garden(), block("new", "3", tree("fig", lemon("claude:f", "FigTree")))),
    )
    fetch = stand_client.grove

    def changed_just_after(connection):
        found = fetch(connection)
        if calls.grove is not more:
            calls.grove = more
            seen.saw("more")
        return found

    monkeypatch.setattr(stand_client, "grove", changed_just_after)
    with shared.stand(calls, seen) as url:
        connection, stop = connections.save(url, "Orchard", ""), threading.Event()
        threading.Thread(target=follower.follow_once, args=(connection, stop), daemon=True).start()
        _until(lambda: "FigTree" in _names())
        stop.set()
        seen.saw("stopped")


def test_a_stand_with_no_stream_to_spare_is_still_fetched(monkeypatch):
    calls, seen = shared.Calls(shared.grove(monkeypatch)), changes.Changes()
    monkeypatch.setattr(changes, "STREAMS_PER_CLIENT", 0)
    with shared.stand(calls, seen) as url:
        follower.follow_once(connections.save(url, "Orchard", ""), threading.Event())
    assert len(_names()) == 3


def test_a_revoked_pairing_is_noticed_at_the_streams_next_sign_of_life(monkeypatch):
    calls, seen = shared.Calls(shared.grove(monkeypatch)), changes.Changes()
    code = codes.issue(time.time(), "maple").typed
    with shared.stand(calls, seen, PAIRING) as url:
        connection = connections.save(url, "Orchard", stand_client.pair(url, code))
        signs = stand_client.signs

        def revoked_after_the_first(connection):
            for n, sign in enumerate(signs(connection)):
                if n:
                    devices.revoke(None)
                yield sign
                seen.saw(n)

        monkeypatch.setattr(stand_client, "signs", revoked_after_the_first)
        with pytest.raises(stand_client.Unpaired):
            follower.follow_once(connection, threading.Event())


def test_what_a_failing_stand_says_is_not_repeated_once_we_send_it_a_cookie():
    class Echo(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_error(502, explain=self.headers.get("Cookie"))

        def log_message(self, *_args):
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), Echo) as httpd:
        threading.Thread(target=httpd.handle_request, daemon=True).start()
        url = f"http://127.0.0.1:{httpd.server_address[1]}"
        with pytest.raises(stand_client.Refused) as refused:
            stand_client.grove(connections.Connection("", url, "", "sentinel"))
    assert str(refused.value) == "it answered 502"
