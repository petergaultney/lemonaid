"""What pith reads from the real `lemonaid lemon where`, the contract `pith.host.lemon_location`
relies on."""

import json
import subprocess

from pith import host, location


def test_where_a_lemon_runs_comes_back_as_its_location(real_lemonaid) -> None:
    recorded = {
        "tty": "/dev/ttys5",
        "tmux_socket": "/tmp/tmux-1/default",
        "tmux_session": "work",
        "tmux_window": 4,
        "tmux_pane_identity": ["%12", 1700000000],
    }
    subprocess.run(
        [real_lemonaid, "inbox", "add", "claude:a", "idle", "--metadata", json.dumps(recorded)],
        check=True,
        capture_output=True,
    )

    found = host.lemon_location("claude:a")

    assert found == location.Location(
        "tmux", "/tmp/tmux-1/default", "work", "4", "%12", "/dev/ttys5"
    )


def test_a_lemon_lemonaid_doesnt_know_has_no_location(real_lemonaid) -> None:
    assert host.lemon_location("claude:nobody") is None
