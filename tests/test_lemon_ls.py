"""`lemonaid lemon ls` marks a Codex lemon on its own server."""

import argparse
import json

from lemonaid.harness.codex import location
from lemonaid.inbox import db
from lemonaid.lemon_facts import listing


def test_codex_lemons_are_marked_by_the_server_their_last_hook_ran_under(monkeypatch, capsys):
    rows = {
        "codex:own": {location.DAEMON_KEY: False},
        "codex:hosted": {location.DAEMON_KEY: True},
        "codex:unknown": {},
        "claude:abc": {location.DAEMON_KEY: False},
    }
    with db.connect() as conn:
        for channel, metadata in rows.items():
            db.add(conn, channel=channel, message="m", metadata=metadata)
        servers = {
            row.channel: listing._server(row)
            for row in (db.get_by_channel(conn, c, unread_only=False) for c in rows)
            if row
        }

    assert servers == {
        "codex:own": "own",
        "codex:hosted": "daemon",
        "codex:unknown": "",
        "claude:abc": "",
    }

    monkeypatch.setattr(
        listing,
        "_entries",
        lambda conn: [
            {
                "lemon_id": "a",
                "harness": "codex",
                "server": "own",
                "session": "s",
                "channel": "codex:own",
            },
            {
                "lemon_id": "b",
                "harness": "codex",
                "server": "daemon",
                "session": "",
                "channel": "codex:hosted",
            },
        ],
    )
    listing._cmd(argparse.Namespace(own_server=True, json=True))
    assert [each["lemon_id"] for each in json.loads(capsys.readouterr().out)] == ["a"]
