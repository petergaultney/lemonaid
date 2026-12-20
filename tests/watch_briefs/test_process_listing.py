from lemonaid.inbox import db
from lemonaid.messages import recipient
from lemonaid.watch import lemon_liveness

from .shared import lemon


def test_one_process_listing_per_probe_sees_an_exit_on_the_next_probe(monkeypatch):
    first, _ = lemon("one", channel="codex:one")
    second, _ = lemon("two", channel="codex:two")
    listings = iter([{"one": ["codex"], "two": ["codex"]}, {"one": ["fish"], "two": ["codex"]}])
    monkeypatch.setattr(recipient, "_every_tty", lambda: next(listings))
    with db.connect() as conn:
        for name in ("one", "two"):
            conn.execute(
                "UPDATE notifications SET metadata = json_set(metadata, '$.tty', ?) WHERE channel = ?",
                (name, f"codex:{name}"),
            )
        conn.commit()
        statuses = {first: "", second: ""}
        before = lemon_liveness.probe(conn, statuses)
        assert not before[first] or before[first].kind != "exited"
        after = lemon_liveness.probe(conn, statuses)
        assert after[first].kind == "exited"
        assert not after[second] or after[second].kind != "exited"
