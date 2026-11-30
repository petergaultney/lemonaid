#!/usr/bin/env python3
"""Stage an inbox of invented sessions on a throwaway tmux server, for screenshots.

    uv run scripts/demo-inbox.py            # left sidebar, cards
    uv run scripts/demo-inbox.py --top      # top strip, columns

Attaches a tmux server named `lemonaid-demo` with the scratch pane already
showing. It reads your own `~/.tmux.conf`, and takes `transparent` from your
lemonaid config, so the demo looks like your tmux and inbox (set
`LEMONAID_DEMO_NO_CONFIG=1` for the stock defaults of both instead). Your
prefix detaches it as usual; `--kill` tears the server and its inbox down.

Everything it touches is its own: the inbox, config, state, briefs and message
inboxes all live under one scratch directory, and the server has its own socket,
so the real inbox is never read, written, or archived by the demo's watchers.
`scripts/demo-screenshot.py` renders the staged server to a PNG.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

SERVER = "lemonaid-demo"
ROOT = Path("/tmp/lemonaid-demo")  # not tempfile.gettempdir(): the brief view shows this path
# Read once, for `transparent`, before `LEMONAID_CONFIG` points at the demo's.
USER_CONFIG = Path(os.environ.get("LEMONAID_CONFIG", "~/.config/lemonaid/config.toml")).expanduser()
DB = ROOT / "demo.db"
BRIEFS = ROOT / "briefs"

# Set before any lemonaid import, so nothing can resolve a real path even
# transiently: seeding or archiving the wrong inbox is the one unrecoverable
# mistake this script could make. The demo server's panes get the same values.
ENVIRONMENT = {
    "LEMONAID_DB": str(DB),
    "LEMONAID_CONFIG": str(ROOT / "config.toml"),
    "LEMONAID_STATE_DIR": str(ROOT / "state"),
    "LEMONAID_BRIEFS_DIR": str(BRIEFS),
    "LEMONAID_MESSAGES_DIR": str(ROOT / "messages"),
}
os.environ.update(ENVIRONMENT)
# Nothing here should reach the tmux server this shell is in; the demo server is
# always named with `-L`, and attaching to it from inside tmux needs these unset.
os.environ.pop("TMUX", None)
os.environ.pop("TMUX_PANE", None)

# Brief-status cards are opt-in; the demo shows them, since they are what a
# session with a brief looks like. The root makes `kitchen` a project with
# worktrees under it, so a brief card leads with it; `pantry` is under no root.
_CONFIG = """\
[[places.roots]]
path = "{kitchen}"

[tui]
brief_status = true
"""


def _config() -> str:
    """The demo's config: `_CONFIG`, plus your `transparent`.

    `transparent` switches the inbox to the terminal's ANSI colors, so without
    it a screenshot shows a different palette from the one you see.
    """
    if os.environ.get("LEMONAID_DEMO_NO_CONFIG") or not USER_CONFIG.exists():
        return _CONFIG.format(kitchen=_DIRS["breadbox"].parent)

    with USER_CONFIG.open("rb") as f:
        transparent = tomllib.load(f).get("tui", {}).get("transparent", False)
    return (
        _CONFIG.format(kitchen=_DIRS["breadbox"].parent)
        + f"transparent = {str(bool(transparent)).lower()}\n"
    )


# Ages, not timestamps: the inbox sorts unread first and then by recency, and a
# screenshot wants that ordering to look like an afternoon's work.
#
# Invented sessions on an invented project. These end up in screenshots, so
# nothing here should resemble a real repo, branch, or path.
_MINUTE = 60
SESSIONS = [
    (
        "pantry-expiry-notifier",
        "unread",
        4 * _MINUTE,
        "claude",
        "src/pantry",
        "feat/expiry-alerts",
        "All four checks green. The notifier now fires 3 days out instead of "
        "on the morning of, which is what the yoghurt incident called for.",
        "",
    ),
    (
        "sourdough-hydration-calc",
        "unread",
        22 * _MINUTE,
        "claude",
        "src/kitchen/baker-percentage",
        "fix/baker-percentage-above-one-hundred",
        "Found the bug: `hydration()` divides by total dough weight rather "
        "than flour weight, so every loaf above 70% came out as 41%.",
        "blocked",
    ),
    (
        "grocery-list-dedupe",
        "read",
        41 * _MINUTE,
        "codex",
        "src/pantry",
        "chore/dedupe",
        "Opened the PR. Nothing left to do until someone reviews it.",
        "waiting",
    ),
    (
        "recipe-import-from-url",
        "read",
        3 * 60 * _MINUTE,
        "claude",
        "src/cookbook",
        "main",
        "Done. Handles JSON-LD, microdata, and the three blog themes that "
        "put the ingredients in a table. Falls back to asking rather than guessing.",
        "done",
    ),
    (
        "spice-rack-inventory",
        "read",
        5 * 60 * _MINUTE,
        "openclaw",
        "notes",
        "",
        "Synced - 7843 bytes, matching the corrected version.",
        "",
    ),
    (
        "leftovers-what-can-i-make",
        "read",
        6 * 60 * _MINUTE,
        "claude",
        "notes",
        "",
        "Here's what I can and can't tell you.",
        "",
    ),
]

# What each session's transcript would have named, so cards show a model rather
# than the provider fallback. OpenClaw's is left unknown: its fallback is the 🦞.
_MODELS = {
    "pantry-expiry-notifier": ("anthropic", "claude-opus-5-5"),
    "sourdough-hydration-calc": ("anthropic", "claude-opus-5-5"),
    "grocery-list-dedupe": ("openai", "gpt-5.6-sol"),
    "recipe-import-from-url": ("anthropic", "claude-fable-5-1"),
    "leftovers-what-can-i-make": ("anthropic", "claude-sonnet-5-5"),
}

# The part of its project each session's brief names, which follows the project on its card.
_AREAS = {"sourdough-hydration-calc": "apps/breadbox"}

# `## Now` for each brief status a session above carries.
_NOW = {
    "blocked": (
        "### Needs you\n\n- Rounding rule: how to round hydration above 100%?\n"
        "- Starter units: grams or cups?\n\n"
        "## Questions\n\n"
        "### Rounding rule\n\n"
        "- **Context:** a 1000 g flour, 1050 g water dough shows 105.0%, and the scale only reads whole grams.\n"
        "- **Options:** round to the nearest 1% (recommended), or keep one decimal.\n"
        "- **After:** I update `hydration.py` and its tests, then the README table.\n\n"
        "### Starter units\n\n"
        "- **Context:** the starter feeding log is in cups, everything else in grams.\n"
        "- **Options:** convert the log to grams (recommended), or show both.\n"
        "- **After:** I add a one-time migration of the old entries.\n"
    ),
    "waiting": "### Waiting on\n\n- Review of the dedupe PR\n",
    "done": "### Done\n\n- Recipe import merged\n",
}


# The main panes end up in the same screenshot as the sidebar, so they show
# invented output too - a real shell would put a real prompt, path, and branch
# on display.
# The cards point at agent sessions, so the pane beside them shows one. Chrome
# copied from Claude Code's TUI - the glyphs are the real ones, hence the noqa;
# the content is the invented recipe project.
_CLAUDE = """\033[38;5;210m ▛▀▖▗▀▖\033[0m  \033[1mClaude Code\033[0m \033[2mv2.1.241\033[0m
\033[38;5;210m ▙▄▘▝▄▘\033[0m  \033[2mOpus 5.5 · ~/src/pantry\033[0m

\033[2m✻ Conversation compacted (ctrl+o for history)\033[0m

\033[38;5;114m⏺\033[0m The expiry check fired on the morning of, which is too late to
  act on. Moving it to three days out.

\033[38;5;114m⏺\033[0m \033[1mRead\033[0m(src/pantry/expiry.py)
  \033[2m⎿  Read 84 lines\033[0m

\033[38;5;114m⏺\033[0m \033[1mEdit\033[0m(src/pantry/expiry.py)
  \033[2m⎿  Updated with 2 additions and 2 removals\033[0m

\033[38;5;114m⏺\033[0m \033[1mBash\033[0m(uv run pytest tests/test_expiry.py -q)
  \033[2m⎿  12 passed in 0.31s\033[0m

\033[38;5;114m⏺\033[0m All four checks green. The notifier now fires 3 days out instead
  of on the morning of, which is what the yoghurt incident called for.

\033[2m─────────────────────────────────────────────────────────────────\033[0m

\033[38;5;110m›\033[0m \033[2mTry "add a test for the leap-year case"\033[0m

  \033[2mOpus 5.5 · feat/expiry-alerts · 34% context\033[0m"""  # noqa: RUF001

# Beside the sourdough brief, whose project is the `kitchen` root.
_CLAUDE_BREADBOX = """\033[38;5;210m ▛▀▖▗▀▖\033[0m  \033[1mClaude Code\033[0m \033[2mv2.1.241\033[0m
\033[38;5;210m ▙▄▘▝▄▘\033[0m  \033[2mOpus 5.5 · ~/src/kitchen/baker-percentage\033[0m

\033[38;5;114m⏺\033[0m \033[1mRead\033[0m(apps/breadbox/hydration.py)
  \033[2m⎿  Read 52 lines\033[0m

\033[38;5;114m⏺\033[0m Found the bug: `hydration()` divides by total dough weight rather
  than flour weight, so every loaf above 70% came out as 41%.

\033[38;5;114m⏺\033[0m Two questions before I fix it, in the brief: how to round above
  100%, and whether the starter log moves to grams.

\033[2m─────────────────────────────────────────────────────────────────\033[0m

\033[38;5;110m›\033[0m

  \033[2mOpus 5.5 · fix/baker-percentage · 21% context\033[0m"""  # noqa: RUF001

_PYTEST = """\033[2m$\033[0m uv run pytest -q
........................................................ [ 71%]
does.......                                              [100%]
\033[38;5;114m67 passed\033[0m in 2.14s"""


def _show(text: str, title: str) -> list[str]:
    """A command that prints `text` and then holds the pane open.

    The demo panes run this instead of a shell. A real shell would put a real
    prompt, path, and branch on screen next to the sidebar - which is the thing
    a public screenshot must not contain - and the interactive shell here is
    xonsh, which does not read POSIX heredocs anyway.
    """
    # The pane title is what a window-status format falls back to for an
    # interpreter process, and its default is the hostname - which is the last
    # identifying thing left in a screenshot of this.
    script = f"print('\\033]2;{title}\\007' + {text!r}); import time; time.sleep(2**31)"
    return [sys.executable, "-c", script]


def _brief(name: str, status: str, modified: float) -> Path:
    path = BRIEFS / f"{name}.md"
    area = f"Area: {_AREAS[name]}\n\n" if name in _AREAS else ""
    path.write_text(f"# {name}\n\nStatus: {status}\n\n{area}## Now\n\n{_NOW[status]}")
    os.utime(path, (modified, modified))  # cards show the brief's age
    return path


# The demo sessions that sit in a window of the demo server, by window name; the rest are not
# anywhere, as most of a real inbox's are not in the one you are looking at.
_WINDOWS = {"sourdough-hydration-calc": "breadbox"}
# The demo session starts here, since a card's project comes from its session's directory, and the
# demo has no real `~/src/kitchen`; the `kitchen` root in the config is this directory's parent.
_DIRS = {"breadbox": ROOT / "src" / "kitchen" / "baker-percentage"}


def _locations() -> dict[str, dict[str, object]]:
    """Where each session in `_WINDOWS` is, as a hook would record it, so that switching to it works."""
    socket = _tmux("display-message", "-p", "#{socket_path}").stdout.strip()
    listing = _tmux(
        "list-panes", "-a", "-F",
        "#{window_name}|#{pane_id}|#{pane_tty}|#{session_name}|#{session_created}|#{start_time}|#{session_id}",
    ).stdout  # fmt: skip
    found: dict[str, dict[str, object]] = {}
    for line in listing.splitlines():
        window, pane, tty, session, created, started, session_id = line.split("|")
        found[window] = {
            "tty": tty,
            "tmux_session": session,
            "tmux_window": window,
            "tmux_pane_identity": [pane, int(started)],
            "tmux_session_order": [int(created), int(started), int(session_id.lstrip("$"))],
            "tmux_socket": socket,
        }
    return found


def _seed(card_fields: str = "") -> None:
    from lemonaid.brief import attached
    from lemonaid.inbox import db

    assert db.get_db_path() == DB, db.get_db_path()
    DB.parent.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    shutil.rmtree(BRIEFS, ignore_errors=True)
    BRIEFS.mkdir()
    fields = ", ".join(f'"{f.strip()}"' for f in card_fields.split(",") if f.strip())
    Path(ENVIRONMENT["LEMONAID_CONFIG"]).write_text(
        _config() + (f"card_fields = [{fields}]\n" if fields else "")
    )
    now = time.time()
    locations = _locations()
    with db.connect() as conn:
        for i, (name, status, age, backend, cwd, branch, message, brief) in enumerate(SESSIONS):
            channel = f"{backend}:demo-{i}"
            db.add(
                conn,
                channel,
                message,
                name,
                {
                    # Absolute, as a real hook records it: `fish_path` shortens
                    # `$HOME` to `~` and leaves an unexpanded `~/...` string as
                    # the unrecognisable `/s/pantry`.
                    "tty": f"/dev/ttys{900 + i}",  # far from the ptys the demo panes get
                    "cwd": str(_DIRS[_WINDOWS[name]] if name in _WINDOWS else Path.home() / cwd),
                    "git_branch": branch,
                    **(locations[_WINDOWS[name]] if name in _WINDOWS else {}),
                    **(
                        {"model_provider": _MODELS[name][0], "model": _MODELS[name][1]}
                        if name in _MODELS
                        else {}
                    ),
                },
                switch_source="tmux",
                created_at=now - age,
                status=status,
            )
            if brief:
                attached.attach(conn, channel, _brief(name, brief, now - age))


def _tmux(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["tmux", "-L", SERVER, *args], capture_output=True, text=True)


def _config_args() -> list[str]:
    """`-f` for the demo server: your own `.tmux.conf` unless told otherwise.

    A screenshot of a server running tmux's built-in defaults doesn't look like
    the thing being demonstrated - windows start at 0, the status bar is the
    stock green - so the demo reads the same config as everything else.
    """
    if os.environ.get("LEMONAID_DEMO_NO_CONFIG"):
        return ["-f", "/dev/null"]

    conf = Path.home() / ".tmux.conf"
    return ["-f", str(conf)] if conf.exists() else []


def _socket() -> str:
    """`$TMUX` for the demo server, which is how the CLI finds it."""
    out = _tmux("display-message", "-p", "#{socket_path}").stdout.strip()
    return f"{out},0,0"


def _position_state(position: str, width: int) -> None:
    """Write the position (and a sidebar's width) this server will start with, before anything reads it."""
    from lemonaid.front_end.tmux import scratch

    path = scratch.get_state_path() / f"tmux-scratch-{SERVER}-position"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(position)
    if width:
        (path.parent / f"tmux-scratch-{SERVER}-width").write_text(str(width))


def _end_server() -> None:
    """End the demo server. It reads your tmux config, which may refuse `kill-server`
    until this alias is removed (see "Guarding the server from scripts" in docs/tmux.md)."""
    from lemonaid.front_end.tmux import server

    for args in (("set-option", "-su", "command-alias[4242]"), ("kill-server",)):
        done = _tmux(*args)
        if done.returncode == 0:
            continue
        if server.gone(done.stderr):
            return

        sys.exit(f"could not end the demo server: {(done.stdout + done.stderr).strip()}")


def _kill() -> None:
    _end_server()
    shutil.rmtree(ROOT, ignore_errors=True)
    print(f"killed {SERVER}, removed {ROOT}")


def _stage(
    position: str, attach: bool = True, width: int = 0, card_fields: str = "", brief: bool = False
) -> None:
    # A previous run's `lma` would otherwise watch the new rows as they are
    # seeded, and the layout is decided when the pane is built, so a leftover
    # pane would render the previous position. Everything is torn down first.
    _end_server()
    for directory in _DIRS.values():
        directory.mkdir(parents=True, exist_ok=True)
    _position_state(position, width)

    _tmux(
        *_config_args(),
        "new-session",
        "-d",
        "-s",
        "demo",
        "-n",
        "pantry",
        "-c",
        str(_DIRS["breadbox"]),
        "-x",
        "200",
        "-y",
        "50",
    )
    # Otherwise the window takes its name from whatever last ran in it, which in
    # a freshly-staged demo is the staging command.
    _tmux("set-window-option", "-t", "demo", "automatic-rename", "off")
    # The pane the CLI spawns is a child of the server, so this is what points
    # the demo's own `lma` at the demo inbox rather than the real one.
    for name, value in ENVIRONMENT.items():
        _tmux("set-environment", "-g", name, value)
    _tmux(
        "respawn-pane",
        "-k",
        "-c",
        str(Path.home()),
        "-t",
        "demo:pantry",
        *_show(_CLAUDE, "pantry"),
    )
    # Named, not indexed: `base-index` is a config setting, so :1 is the first
    # window on one server and the second on another.
    _tmux(
        "new-window", "-t", "demo", "-n", "tests", "-c", str(Path.home()), *_show(_PYTEST, "tests")
    )
    _tmux("set-window-option", "-t", "demo:tests", "automatic-rename", "off")
    _tmux(
        "new-window",
        "-t",
        "demo",
        "-n",
        "breadbox",
        "-c",
        str(_DIRS["breadbox"]),
        *_show(_CLAUDE_BREADBOX, "breadbox"),
    )
    _tmux("set-window-option", "-t", "demo:breadbox", "automatic-rename", "off")
    _tmux("select-window", "-t", "demo:pantry")
    _seed(card_fields)

    # Created through the CLI so the demo exercises the real path - position,
    # sizing, and the follow hooks all come from the code under review.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "lemonaid.cli",
            "tmux",
            "scratch",
            "--follow",
            f"--position={position}",
        ],
        env={**os.environ, "TMUX": _socket()},
        capture_output=True,
    )
    time.sleep(2)
    # The cursor starts on the first row and would hide its brief colour; put it
    # on the session the main pane shows instead.
    scratch_pane = _tmux("show-options", "-gqv", "@lemonaid_scratch_pane").stdout.strip()
    _tmux("send-keys", "-t", scratch_pane, "Down", "Down")
    time.sleep(1)
    if brief:  # the sourdough lemon, first in the inbox, has questions for you
        _tmux("send-keys", "-t", scratch_pane, "Up", "Up", "b")
        time.sleep(2)
    print(f"staged on tmux -L {SERVER} ({position}).")
    if attach:
        print("attaching; Ctrl-b d to detach.")
        os.execvp("tmux", ["tmux", "-L", SERVER, "attach", "-t", "demo"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", action="store_true", help="top strip instead of left sidebar")
    parser.add_argument("--kill", action="store_true", help="tear down the server and its inbox")
    parser.add_argument("--no-attach", action="store_true", help="stage it but stay in this shell")
    parser.add_argument("--width", type=int, default=0, help="the left sidebar's columns")
    parser.add_argument(
        "--card-fields",
        default="",
        help="`[tui] card_fields`, comma-separated, e.g. project,branch",
    )
    parser.add_argument(
        "--brief", action="store_true", help="open the sourdough brief in the sidebar"
    )
    args = parser.parse_args()

    if args.kill:
        _kill()
        return

    _stage(
        "top" if args.top else "left", not args.no_attach, args.width, args.card_fields, args.brief
    )


if __name__ == "__main__":
    main()
