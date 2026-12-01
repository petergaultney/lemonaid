"""Stands in for lemonaid's host commands: `brief id --self --json` and `watch doc --signature`.

FAKE_BRIEF_ID and FAKE_CHANNEL say who the caller is; with neither, it can't be identified.
FAKE_SIGNATURE stands in for the doc's `--me`.
"""

import json
import os
import sys

args = sys.argv[1:]
brief_id, channel = os.environ.get("FAKE_BRIEF_ID", ""), os.environ.get("FAKE_CHANNEL", "")
if args[:2] == ["brief", "id"]:
    if brief_id:
        print(json.dumps({"lemon_id": brief_id, "channel": channel, "error": None}))
    elif channel:
        print(json.dumps({"error": f"No brief attached to {channel!r}", "channel": channel}))
    else:
        print(json.dumps({"error": "Cannot identify this lemon"}))
        sys.exit(1)
elif args[:3] == ["watch", "doc", "--signature"]:
    print(os.environ.get("FAKE_SIGNATURE") or f"{brief_id.partition('.')[0]} (Author)")
