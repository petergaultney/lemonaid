"""A stand-in for the `lemonaid` commands pith calls (`pith.host`), for tests: plain Python,
nothing from lemonaid. Its inbox is a JSON file, `FAKE_LEMONAID_STATE`; `FAKE_SIGNATURE` and
`FAKE_CHANNEL` are what `watch doc --signature` and `brief id --self --json` answer, with
`FAKE_INBOX_DOWN` set every inbox command fails, and `FAKE_INBOX_SLOW` makes each one
take that many seconds first. `FAKE_LEMONS` holds what `lemon where` answers for each channel,
as JSON; `lemon open-beside` and `go` succeed, unless `FAKE_TERMINAL_REFUSES` is set, and
each is recorded as a line of JSON in `FAKE_LEMONAID_STATE` with `.terminal` after it."""

import argparse
import json
import os
import pathlib
import sys


def _rows() -> dict:
    path = pathlib.Path(os.environ["FAKE_LEMONAID_STATE"])
    return json.loads(path.read_text()) if path.exists() else {}


def _save(rows: dict) -> None:
    pathlib.Path(os.environ["FAKE_LEMONAID_STATE"]).write_text(json.dumps(rows))


def main() -> int:
    args = sys.argv[1:]
    if args[:3] == ["brief", "id", "--self"]:
        channel = os.environ.get("FAKE_CHANNEL", "")
        if not channel:
            print(json.dumps({"error": "no brief"}))
            return 1
        print(json.dumps({"channel": channel, "error": None}))
        return 0
    if args[:3] == ["watch", "doc", "--signature"]:
        signature = os.environ.get("FAKE_SIGNATURE", "")
        print(signature or "no signature: no brief")
        return 0 if signature else 2
    if args[:2] == ["lemon", "where"]:
        found = json.loads(os.environ.get("FAKE_LEMONS") or "{}").get(args[2])
        if found is None:
            print(f"lemonaid lemon where: No active lemon for {args[2]!r}", file=sys.stderr)
            return 1
        print(json.dumps(found))
        return 0
    if args[:2] == ["lemon", "open-beside"] or args[0] == "go":
        if os.environ.get("FAKE_TERMINAL_REFUSES"):
            print("not brought forward: you aren't in a pane of that tmux server", file=sys.stderr)
            return 1
        with open(os.environ["FAKE_LEMONAID_STATE"] + ".terminal", "a") as ran:
            ran.write(json.dumps(args) + "\n")
        return 0
    if args[0] == "inbox" and (pause := os.environ.get("FAKE_INBOX_SLOW")):
        import time

        time.sleep(float(pause))
    if args[0] == "inbox" and os.environ.get("FAKE_INBOX_DOWN"):
        print("lemonaid: the inbox is down", file=sys.stderr)
        return 1
    if args[:2] == ["inbox", "add"]:
        parser = argparse.ArgumentParser()
        parser.add_argument("channel")
        parser.add_argument("message")
        parser.add_argument("-n", dest="name")
        parser.add_argument("--under")
        parser.add_argument("--hide-when-read", action="store_true")
        parser.add_argument("--metadata")
        a = parser.parse_args(args[2:])
        rows = _rows()
        row_id = rows.get(a.channel, {}).get("id") or len(rows) + 1
        rows[a.channel] = {
            "id": row_id,
            "channel": a.channel, "message": a.message, "name": a.name, "under": a.under,
            "hide_when_read": a.hide_when_read, "metadata": json.loads(a.metadata or "{}"),
            "status": "unread",
        }  # fmt: skip
        _save(rows)
        print(f"Added notification {row_id}")
        return 0
    if args[:2] == ["inbox", "get"]:
        found = [r for r in _rows().values() if str(r["id"]) == args[2]]
        print(json.dumps(found[0] if found else None))
        return 0
    if args[:3] == ["inbox", "read", "--channel"]:
        rows = _rows()
        if args[3] not in rows:
            print(f"No notification {args[3]}", file=sys.stderr)
            return 1
        rows[args[3]]["status"] = "read"
        _save(rows)
        return 0
    if args[:3] == ["inbox", "snoozed", "--json"]:
        import time

        rows = _rows()  # as lemonaid does, wake those whose time is up before listing
        for row in rows.values():
            if row["status"] == "snoozed" and row.get("until", float("inf")) <= time.time():
                row["status"] = "unread"
        _save(rows)
        print(json.dumps([r for r in rows.values() if r["status"] == "snoozed"]))
        return 0
    if args[:3] == ["inbox", "list", "--json"]:
        print(json.dumps([r for r in _rows().values() if r["status"] == "unread"]))
        return 0
    print(f"fake lemonaid: unknown command {args}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
