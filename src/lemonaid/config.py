"""Configuration management for lemonaid."""

import datetime as dt
import functools
import os
import re
import string
import sys
import tomllib
import unicodedata
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from . import (
    auto_read,
    codex_config,
    docs_config,
    keys,
    launch_config,
    messages_config,
    palette,
    po_box_config,
    restore_config,
    rules_config,
    stand_config,
    status_registry,
    tasks_config,
    watch_config,
)
from .grove.kinds import choosing
from .inbox import context_use, openers, snooze_time
from .skills import source_config
from .usage import settings


def get_config_path() -> Path:
    """The config file, `LEMONAID_CONFIG` overriding the XDG default."""
    if override := os.environ.get("LEMONAID_CONFIG"):
        return Path(override).expanduser()

    xdg_config = Path.home() / ".config"
    return xdg_config / "lemonaid" / "config.toml"


def get_default_config() -> str:
    """Return the default config file contents."""
    return """\
# Lemonaid configuration

# Switch-handlers are auto-selected based on the notification's switch-source.
# No configuration needed for tmux/wezterm - they just work.

# Session templates are named after the harness their lemon window starts.
# `--harness NAME` picks one; without it, `default` is used.
# [tmux-session.templates]
# claude = ["emacsclient -nw .", "claude", ""]
# codex = ["emacsclient -nw .", "codex --no-daemon", ""]
# default = "claude"

[tmux-window]
# Apps hidden behind an interpreter whose names should replace the directory.
named_processes = []
# Label the tab of a Claude or Codex lemon with a brief, from its name, slug, model,
# model_short, emoji and harness.
# lemon_label = "🍋 {name} ({model_short})"

[wezterm]
# How to resolve pane from notification metadata
# Options: "tty" (match TTY to pane), "metadata" (use workspace/pane_id from metadata)
resolve_pane = "tty"
"""


@dataclass
class WeztermConfig:
    """Configuration for the WezTerm handler."""

    resolve_pane: str = "tty"  # "tty" or "metadata"


@dataclass
class TmuxSessionConfig:
    """Configuration for tmux session templates."""

    templates: dict[str, list[str]] = field(default_factory=dict)
    shapes: dict[str, launch_config.Shape] = field(default_factory=dict)
    launch: launch_config.Settings = field(default_factory=launch_config.Settings)
    # 0-based index into the template window list: which window to replace
    # with the resume command when spawning a session from history.
    resume_window: int = 0
    # 0-based template window whose command accepts an initial prompt. None
    # follows resume_window, since both normally identify the lemon window.
    harness_window: int | None = None
    # Extra directories a Codex lemon may write, beyond the lemonaid database and
    # state directories (review-doc folders, for instance).
    codex_writable_roots: tuple[Path, ...] = ()
    # Where the scratch pane sits: "top" or "left".
    scratch_position: str = "left"
    # Size of the scratch pane along the axis it splits. A top pane is measured
    # in rows and a left one in columns, so the two are stored separately -
    # switching position keeps the size you chose for each.
    scratch_height: str = "10"
    scratch_width: str = "45"
    # What `tmux scratch` opens the pane on: "inbox", or "brief" for the brief of
    # the window you pressed it in. `--view` overrides it per binding.
    scratch_view: str = "inbox"
    # When true, the scratch pane follows across window/session switches.
    follow_scratch: bool = False
    autosave_scratch_size: bool = False
    grove_brings_follow_pane: bool = False
    popup_margin: int = 0  # cells a fast popup, such as the grove's, leaves clear on every side

    def get_template(self, name: str) -> list[str] | None:
        """Get a template by name."""
        return self.templates.get(name)


@dataclass
class TmuxWindowConfig:
    """Configuration for tmux status-line window names."""

    # Entrypoints hidden behind an interpreter process. Once found in the pane
    # process tree, these replace the directory with the configured name.
    named_processes: tuple[str, ...] = ()
    # A template for the label of a tab whose active pane holds a lemon with a brief;
    # "" keeps every tab's usual label.
    lemon_label: str = ""


@dataclass
class KeybindingsConfig:
    """Configuration for TUI keybindings.

    Each command field is a string where each character is a valid key binding.
    For example, quit="qQ" means both 'q' and 'Q' will quit.

    The up_down field is a 2-character string: up, down.
    For vim: "kj", for Norman WASD-style: "ri".
    Empty string means use default arrow keys only.
    """

    quit: str = "q"
    select: str = ""  # Additional keys for selecting (Enter always works)
    refresh: str = "g"
    jump_unread: str = "u"
    mark_read: str = "M"
    mark_unread: str = "alt+m"  # one key name, like move_pin_up
    hide: str = "H"  # Toggle Hidden: yes in the selected lemon's brief
    edit_brief: str = "e"  # Edit the selected lemon's brief in $EDITOR (`brief edit`)
    archive: str = "A"
    rename: str = "r"
    snooze: str = "s"  # Snooze a session out of the inbox for a while
    snoozed_list: str = "S"  # Toggle the snoozed-sessions view
    usage_view: str = "U"  # Toggle the usage-pace view
    undo: str = "Z"  # Undo the last inbox state change
    history: str = "h"  # Toggle history view
    search: str = "/"  # Search the inbox, or filter history
    copy_resume: str = "c"  # Copy resume command to clipboard
    handoff: str = "alt+h"  # One modified key
    onto_daemon: str = "alt+d"  # Restart a Codex lemon on Codex's shared daemon
    resume_detached: str = "R"  # Resume a detached session from the inbox
    tmux_resume: str = "T"  # Spawn tmux session around a history entry
    brief: str = "b"  # Show the session's brief in a tmux popup
    pin: str = "P"  # Pin a session to a fixed place in the list, or unpin it
    group_tree: str = "G"  # Make a group of the selected lemon, its children and theirs
    group_add: str = "+"  # Put the selected lemon in a group, picked or new
    group_remove: str = "-"  # Take a lemon out of its group; on a header, delete the group
    group_color: str = "C"  # Save a color for the group under the cursor
    # Unlike the fields above, these name one key each rather than a set of
    # single-character alternatives, so that they can be a named key or carry a modifier.
    brief_key: str = ""  # A second key for brief
    inbox: str = "i"  # In a brief view, back to the inbox list
    group_key: str = "tab"  # Open or collapse the group of the row under the cursor
    grove: str = "space"  # Open the grove map, and close it again
    move_pin_up: str = "shift+up"
    move_pin_down: str = "shift+down"
    first: str = "ctrl+a"  # The top row of the list; Home always works too
    last: str = "ctrl+e"  # The bottom row of the list; End always works too
    dialog_accept: str = "A"  # Accept the offer an error dialog makes (archive, copy)
    save_size: str = "ctrl+s"  # Save the scratch pane size (follow mode only)
    flip_position: str = "F"  # Move the scratch pane between top and left
    fold: str = "w"  # Show or hide the sessions folded at the bottom of the list
    attention: str = "!"  # Turn attention mode on or off: rows only for what needs you
    notes: str = "N"  # Show or hide the [tui] notes file under the sessions
    # In a brief view, the questions under what a lemon needs from you.
    question_previous: str = "["
    question_next: str = "]"
    answer: str = "a"  # Type an answer, sent to the lemon with `lemonaid tell`
    answer_yes: str = "Y"  # Immediately answer the selected question "Yes, approved"
    # In a brief view, your threads with the lemon, which stand in its brief.
    new_thread: str = "t"  # Type a question that starts one
    reply_thread: str = "R"  # Reply in the thread `next_thread` went to
    next_thread: str = "v"  # Go to the brief's threads, each in turn
    fold_thread: str = "z"  # Collapse or open the thread `next_thread` went to
    delete_thread: str = "X"  # Delete that thread, after you confirm
    # Digits 1-9 then 0 switch to that row of the list, counting from the top.
    jump_by_number: bool = True
    up_down: str = ""  # 2-char string: up, down (e.g., "kj" for vim)


# What a card's second line can show, and a column row's directory column.
CARD_FIELDS = ("time", "age", "project", "branch", "cwd")


@dataclass
class TuiConfig:
    """Configuration for the TUI."""

    transparent: bool = False  # Use ANSI colors for terminal transparency
    refresh_interval: float = 0.33  # Seconds between TUI refreshes
    card_unread_style: str = "dot"  # "dot" or a full-width "bar"
    # The second line of a card, in order; any of CARD_FIELDS.
    card_fields: tuple[str, ...] = ("time", "project", "branch")
    brief_status: bool = False
    # Show a mid-turn lemon as active, whatever its brief's Status says.
    mid_turn_working: bool = False
    # Show each attached brief's short name after its session name.
    brief_names_in_inbox: bool = False
    project_name_colors: bool = False
    # Group name -> `#rrggbb`, used instead of the group's automatic color
    # unless `lemonaid group color` or the inbox saved one.
    group_colors: dict[str, str] = field(default_factory=dict)
    # Override the selected inbox row background. Otherwise dark themes use a deeper blue.
    active_row_color: str | None = None
    # Override the selected inbox row background while the scratch pane is not
    # receiving keys. Otherwise the selected row's colour, blended toward the background.
    inactive_row_color: str | None = None
    # Brief statuses whose read, unpinned sessions fold into one group at the
    # bottom of the list. Empty folds nothing.
    fold_statuses: list[str] = field(default_factory=list)
    # A group's lead (the member with the most descendants in it) sorts first among the group's rows.
    group_lead_first: bool = True
    # The scratch pane's title bar and bottom edge while it will receive keys.
    focus_color: str = "#2bd9cf"
    # Fades the whole inbox while its tmux pane is not selected: "off", "dim" (the
    # terminal's faint attribute) or a percentage that blends colours toward the background.
    unfocused_dim: str = "off"
    # A single activation of a lemon row shows it without taking focus from the
    # inbox; a second within `double_activate_ms` takes focus.
    double_activate_focus: bool = False
    double_activate_ms: int = 400
    # The status line shows the longest the event loop was blocked in the last minute.
    show_loop_stalls: bool = False
    # A Markdown file shown under the sessions when they are cards. None shows nothing.
    notes: Path | None = None
    # How far an arrow key moves the grove view, in screen columns across and rows down.
    grove_pan_columns: int = 2
    grove_pan_rows: int = 1
    # Let a zoomed block's trees grow past a grown tree's size.
    grove_big_trees: bool = False
    # Stand the lemons in no group in the packhouse at the grove's middle; off, they are block 0.
    grove_packhouse: bool = False
    # The kinds of tree the grove grows (`grove/kinds/choosing.py`); with several, each tree is one of them.
    grove_trees: tuple[str, ...] = ("citrus",)
    # The number of the lemons in no group, 0 or 1; the groups are numbered from the next one.
    grove_first_block: int = 0
    # Days a group with no lemons keeps its block number before another group may take it.
    grove_number_hold_days: float = 5.0
    # Seconds a working lemon's pulse takes, from rest to darkest and back.
    grove_pulse_seconds: float = 4.5
    # Hours an unread lemon's age color takes to fade halfway from lime to deep sea.
    unread_half_life_hours: float = 2.0
    # How solid the grove window's background is: 1 hides the terminal under it, lower shows it through.
    grove_window_opacity: float = 1.0
    # Whether the grove window draws tree crowns over the text blocks; off, the text blocks draw over the crowns.
    grove_window_crowns_on_top: bool = True
    # Whether the grove window draws footpaths from a parent lemon's tree to its children's trees.
    grove_window_paths: bool = False
    # How much of the terminal's front window the grove window must cover to count as over it:
    # over it, the window covers the terminal and hides after a jump; elsewhere it stays where it
    # was left and stays up.
    grove_window_cover_share: float = 0.1
    # Seconds the brief view's attention line shows a brief's new status after it changes.
    status_pulse_seconds: float = 10.0
    # The key that flips a zoomed block's lemon lists to their other page, and whether it shows
    # that page while held (`hold`) or until pressed again (`toggle`).
    grove_flip_key: str = ";"
    grove_flip: str = "hold"
    grove_select_key: str = "tab"
    keybindings: KeybindingsConfig = field(default_factory=KeybindingsConfig)
    # Override the label shown for each backend in the TUI.
    # Keys are channel prefixes (claude, codex, openclaw, opencode); values are display strings.
    # Unset backends default to their channel prefix.
    backend_labels: dict[str, str] = field(default_factory=dict)
    # Where each harness or model counts as 100% context used; unset is its whole window.
    context_threshold: dict[str, context_use.Threshold] = field(default_factory=dict)


@dataclass
class BriefConfig:
    """Configuration for showing briefs."""

    # Shell command printing a PR's state (open, draft, merged, closed) for
    # `{ref}`, a PR number or URL, run in the lemon's place. Unset shows no state.
    pr_state: str = ""
    # Shell command printing a PR's URL for `{ref}`, a PR number, run in the
    # caller's directory. Lets `brief pr add` take a number instead of a URL.
    pr_url: str = ""
    # Shell command printing a new lemon's name, the part of its Lemon-ID after
    # the dot. Unset names it with a random two-word WordyBin.
    name: str = ""
    # Days a lemon's brief can sit idle, with no session live, before its name
    # may go to a new lemon. 0 never frees a name.
    name_idle_days: int = 14
    # Days a brief can go unused before a daily sweep moves it and its mailbox to the
    # attic (`brief archive --idle-days`). 0 never sweeps.
    archive_idle_days: int = 14
    # The most briefs one daily sweep may move. A sweep that finds more moves none and
    # says so in the inbox. 0 never limits it.
    archive_sweep_max: int = 20
    # Obsidian vault roots, expanded. A bare `.md` path under one becomes an
    # `obsidian://` link.
    vaults: tuple[Path, ...] = ()
    # Statuses whose brief shows its Executive Summary of Results expanded; any
    # other brief shows it collapsed to one line.
    summary_open: tuple[str, ...] = ("done", "merge", "approve", "outside")
    # A collapsed summary at least this many characters long says how long it is,
    # since that much text suggests real content rather than a placeholder.
    summary_long: int = 300
    # Who a new top-level brief names in `responsible-parties`. Unset is the
    # account's full name; a child copies its parent's.
    responsible_parties: tuple[str, ...] = ()
    # The Status words, most urgent first: the defaults changed or added to by
    # `[[brief.statuses]]` entries. See `lemonaid brief statuses`.
    statuses: tuple[status_registry.Status, ...] = status_registry.DEFAULTS


@dataclass
class InboxConfig:
    """Configuration for the inbox rows themselves."""

    close_search_on_switch: bool = True
    # A completed turn whose final message matches one of these, from its
    # start, leaves its session read instead of unread.
    auto_read: tuple[re.Pattern[str], ...] = ()
    # A lemon's first turn at or after this local time each day is told the date.
    day_starts: dt.time = dt.time(6, 0)
    # A snooze of a day or more, and the 'morning' snooze, ends at this local time.
    snooze_day_starts: dt.time = snooze_time.DEFAULT_DAY_START
    # The snooze picker's presets, in `inbox snooze` syntax.
    snooze_presets: tuple[str, ...] = snooze_time.DEFAULT_PRESETS
    # A program lma keeps running to order and fold its list; see docs/arrange.md.
    arrange: str = ""
    # Let the arranger fold an unread row, which otherwise stays in the list.
    arrange_may_fold_unread: bool = False
    ungrouped_first: bool = True
    # Minutes a lemon may sit idle on a PR it owns the next move on before its card says "stuck".
    stall_minutes: float = 15.0
    # Commands a row may ask Enter to run on its file; see inbox/openers.py.
    openers: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass
class OpenclawConfig:
    """Configuration for OpenClaw integration."""

    remote_host: str | None = None  # SSH host for remote session files


@dataclass
class BackendConfig:
    """Configuration for a lemon backend (claude, codex, etc)."""

    resume_command: str = ""
    submit_key: str = "Enter"


@dataclass(frozen=True)
class PlaceRoot:
    """Shell commands for acquiring and releasing directories under one root.

    lemonaid knows about directories and terminals; it does not know what a
    worktree is. A root that manages its directories with some external tool
    declares that tool here, and lemonaid substitutes and runs it.

    `{key}` is opaque - whatever the configured tool names directories by. For a
    git-worktree tool it is a branch name; lemonaid neither knows nor checks
    that. `{dir}` is an absolute path.

    Every command is optional. Unset means that capability no-ops for this root,
    which is how a plain clone (nothing to list, create, or destroy) coexists
    with a worktree repo.
    """

    path: Path
    name: str = ""  # the project's name on brief cards; the root's directory name when unset
    list: str = ""  # candidate directories, one absolute path per line
    path_of: str = ""  # {key} -> the directory for that key
    create: str = ""  # acquire a directory for {key}
    destroy: str = ""  # release the directory for {key}
    inspect: str = ""  # one short display line about {dir}
    project_name: str = ""  # {dir} -> one project label for inbox rows
    # Keys that must never be destroyed, no matter how they are asked for. A
    # worktree repo usually has one directory the others are branched from, and
    # losing it is not the sort of mistake a --force flag should be able to make.
    protected: tuple[str, ...] = ("main", "master")
    open_prs: str = ""  # open PRs, one '<branch> <number>' line each
    # The user lets Claude trust every directory under this root without its folder-trust
    # prompt, so `lemon move` records that trust for a Claude lemon it moves here.
    claude_trust: bool = False

    def is_protected(self, key: str) -> bool:
        return key in self.protected

    def has_namespace(self) -> bool:
        """Whether keys mean anything here.

        Without a way to either list directories or resolve one from a key, a
        root has no vocabulary of its own - a name handed to it could not have
        referred to a directory it manages. Such a root exists so `place list`
        reports its directory; it does not claim the names used inside it.
        """
        return bool(self.list or self.path_of)


@functools.lru_cache(maxsize=1024)
def _lineage(directory: str) -> frozenset[Path]:
    """*directory*, resolved, and every directory above it.

    Cached: the inbox asks for every row's directory on every refresh.
    """
    resolved = Path(directory).expanduser().resolve()
    return frozenset((resolved, *resolved.parents))


@dataclass
class PlacesConfig:
    roots: list[PlaceRoot] = field(default_factory=list)
    # Sessions that must never be torn down. Separate from a root's `protected`
    # keys: that guards a directory, this guards a session, and a long-lived
    # catchall session often isn't tied to any one managed directory.
    protected_sessions: tuple[str, ...] = ()

    def is_protected_session(self, session: str) -> bool:
        return session in self.protected_sessions

    def root_for(self, directory: str | Path) -> PlaceRoot | None:
        """The configured root that *directory* lives under, innermost first."""
        lineage = _lineage(str(directory))
        return max(
            (root for root in self.roots if root.path in lineage),
            key=lambda root: len(root.path.parts),
            default=None,
        )

    def namespaced_root_for(self, directory: str | Path) -> PlaceRoot | None:
        """The root whose key vocabulary applies in *directory*, if any.

        This decides how a name is read: inside such a root a name is a key, and
        failing to resolve one means create-or-typo. Outside every one of them,
        no root could have meant it, so it is free to mean something else.
        """
        root = self.root_for(directory)
        return root if root is not None and root.has_namespace() else None


@dataclass
class Config:
    """Lemonaid configuration."""

    handlers: dict[str, str] = field(default_factory=dict)
    wezterm: WeztermConfig = field(default_factory=WeztermConfig)
    tmux_session: TmuxSessionConfig = field(default_factory=TmuxSessionConfig)
    tmux_window: TmuxWindowConfig = field(default_factory=TmuxWindowConfig)
    tui: TuiConfig = field(default_factory=TuiConfig)
    brief: BriefConfig = field(default_factory=BriefConfig)
    inbox: InboxConfig = field(default_factory=InboxConfig)
    openclaw: OpenclawConfig = field(default_factory=OpenclawConfig)
    backends: dict[str, BackendConfig] = field(default_factory=dict)
    places: PlacesConfig = field(default_factory=PlacesConfig)
    watch: watch_config.WatchConfig = field(default_factory=watch_config.WatchConfig)
    usage: settings.UsageConfig = field(default_factory=settings.UsageConfig)
    messages: messages_config.MessagesConfig = field(default_factory=messages_config.MessagesConfig)
    po_box: po_box_config.PoBoxConfig = field(default_factory=po_box_config.PoBoxConfig)
    docs: docs_config.DocsConfig = field(default_factory=docs_config.DocsConfig)
    codex: codex_config.CodexConfig = field(default_factory=codex_config.CodexConfig)
    tasks: tasks_config.TasksConfig = field(default_factory=tasks_config.TasksConfig)
    restore: restore_config.RestoreConfig = field(default_factory=restore_config.RestoreConfig)
    stand: stand_config.StandConfig = field(default_factory=stand_config.StandConfig)
    skill_sources: tuple[source_config.Source, ...] = ()
    rules: rules_config.RulesConfig = field(default_factory=rules_config.RulesConfig)

    def get_handler(self, channel: str) -> str | None:
        """Get the handler for a channel, using pattern matching."""
        for pattern, handler in self.handlers.items():
            if fnmatch(channel, pattern):
                return handler
        return None


def _group_colors(raw: object) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}

    colors = {str(k): v for k, v in raw.items() if isinstance(v, str) and palette.is_color(v)}
    for name in raw.keys() - colors.keys():
        print(
            f"Warning: [tui.group_colors] {name!r} is not a #rrggbb colour; ignored",
            file=sys.stderr,
        )

    return colors


@functools.lru_cache(maxsize=1)
def _config_as_of(path: Path, changed: float) -> Config:
    return load_config(path)


def _current_config() -> Config:
    """The config, read again only when its file changes; for drawing, which happens too often
    to load it each time."""
    path = get_config_path()
    try:
        changed = path.stat().st_mtime
    except OSError:
        return Config()

    return _config_as_of(path, changed)


def brief_statuses() -> tuple[status_registry.Status, ...]:
    """The configured statuses, as the config file says now."""
    return _current_config().brief.statuses


def grove_trees() -> tuple[str, ...]:
    """`[tui] grove_trees` as the config file says now."""
    return _current_config().tui.grove_trees


def load_config(config_path: Path | None = None) -> Config:
    """Load configuration from file, or return defaults."""
    if config_path is None:
        config_path = get_config_path()

    if not config_path.exists():
        return Config()

    try:
        with open(config_path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        # Log warning but return defaults
        print(f"Warning: Could not load config from {config_path}: {e}", file=sys.stderr)
        return Config()

    return _parse_config(data)


LEMON_LABEL_FIELDS = ("name", "slug", "model", "model_short", "emoji", "harness")


def lemon_label_problem(template: str) -> str | None:
    """Why *template* can't be a `lemon_label`, or None when it can.

    A field inside a format spec (`{name:{slug}}`) is refused: its spec would be another
    field's value, which formats here as "" and fails on a real lemon. With every spec
    fixed, formatting the template with "" for each field proves it formats with any
    strings, so rendering a lemon's label can't raise.

    A control character is refused too: the label client sends the label in a one-line
    tmux command, which a line break would split in two.
    """
    if any(unicodedata.category(char) == "Cc" for char in template):
        return "it has a control character, such as a line break"
    formatter = string.Formatter()
    try:
        for _, named, spec, _ in formatter.parse(template):
            if named is None:
                continue
            if named not in LEMON_LABEL_FIELDS:
                return f"{{{named}}} is not one of {{{'}, {'.join(LEMON_LABEL_FIELDS)}}}"
            if spec and any(inner is not None for _, inner, _, _ in formatter.parse(spec)):
                return f"{{{named}:{spec}}} has a field inside its format spec"
        formatter.format(template, **dict.fromkeys(LEMON_LABEL_FIELDS, ""))
    except ValueError as error:
        return str(error)
    return None


def _lemon_label(raw: object) -> str:
    if not isinstance(raw, str):
        problem = "it is not a string"
    elif not (problem := lemon_label_problem(raw)):
        return raw
    print(f"Warning: [tmux-window] lemon_label is ignored: {problem}", file=sys.stderr)
    return ""


def _card_fields(raw: object) -> tuple[str, ...]:
    """`[tui] card_fields`, reporting and skipping any name it doesn't know."""
    default = TuiConfig.card_fields
    if raw is None:
        return default
    if not isinstance(raw, list):
        print(
            f"Warning: [tui] card_fields must be a list of {', '.join(CARD_FIELDS)}",
            file=sys.stderr,
        )
        return default

    for name in raw:
        if name not in CARD_FIELDS:
            print(
                f"Warning: [tui] card_fields: ignoring {name!r}, not one of {', '.join(CARD_FIELDS)}",
                file=sys.stderr,
            )
    return tuple(dict.fromkeys(name for name in raw if name in CARD_FIELDS))


def _unfocused_dim(raw: object) -> str:
    """`off`, `dim`, or a percentage from 1 to 99 as a string."""
    if raw in ("off", "dim"):
        return raw

    if isinstance(raw, int | float | str) and not isinstance(raw, bool):
        try:
            percent = float(raw)
        except ValueError:
            percent = 0.0
        if 0 < percent < 100:
            return f"{percent:g}"

    print(
        f'Warning: [tui] unfocused_dim must be "off", "dim" or a percentage from 1 to 99, not {raw!r}',
        file=sys.stderr,
    )
    return "off"


# Keys that already mean something in the grove: letters, digits and `.` pick, and the rest
# close it, search, show help, back out or, in select mode, undo a step of the choice.
_GROVE_KEYS = {".", " ", "/", "?", "space", "escape", "enter", "tab", "backspace"}

_PATHS_KEY = "\\"  # the grove window shows and hides its paths with it, so the flip key can't be it


def _grove_flip_key(raw: object) -> str:
    if (
        isinstance(raw, str)
        and raw
        and not (len(raw) == 1 and raw.isalnum())
        and raw.lower() not in _GROVE_KEYS | {_PATHS_KEY}
    ):
        return raw

    print(
        f"Warning: [tui] grove_flip_key can't be a letter, a digit, or a key the grove uses, as {raw!r} is",
        file=sys.stderr,
    )
    return ";"


# Keys that move the grove view, which select mode would take from them.
_GROVE_MOVES = {
    *(f"{shift}{arrow}" for shift in ("", "shift+") for arrow in ("left", "right", "up", "down")),
    "home",
    *")!@#$%^&*",
    *(f"alt+{key}" for key in "012345678"),
}


def _grove_select_key(raw: object, flip_key: str) -> str:
    if (
        isinstance(raw, str)
        and raw
        and not (len(raw) == 1 and raw.isalnum())
        and raw.lower() not in (_GROVE_KEYS - {"tab"}) | _GROVE_MOVES | {flip_key}
    ):
        return raw

    print(
        f"Warning: [tui] grove_select_key can't be a letter, a digit, or a key the grove uses, as {raw!r} is",
        file=sys.stderr,
    )
    return "tab"


def _grove_flip(raw: object) -> str:
    if raw in ("hold", "toggle"):
        return str(raw)

    print(f'Warning: [tui] grove_flip must be "hold" or "toggle", not {raw!r}', file=sys.stderr)
    return "hold"


def _grove_trees(raw: object) -> tuple[str, ...]:
    """`[tui] grove_trees`, a name or a list of them, reporting any no kind of tree has."""
    named = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else [raw]
    known = tuple(n for n in named if isinstance(n, str) and not choosing.unknown((n,)))
    if len(known) < len(named):
        print(
            f"Warning: [tui] grove_trees can name {', '.join(choosing.names())}, not "
            f"{', '.join(repr(n) for n in named if n not in known)}",
            file=sys.stderr,
        )
    return known or TuiConfig.grove_trees


def _notes(raw: object) -> Path | None:
    """`[tui] notes`, reporting anything that is not a path."""
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        print(
            f"Warning: [tui] notes must be a file path, not {type(raw).__name__}", file=sys.stderr
        )
        return None
    return Path(raw).expanduser()


def _idle_days(raw: object, key: str = "name_idle_days") -> int:
    """`[brief] <key>`, or the default when it is not a whole number of days."""
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return raw

    print(
        f"Warning: [brief] {key} must be a whole number of days, not {raw!r}; using 14",
        file=sys.stderr,
    )
    return 14


def _count(raw: object, key: str, default: int) -> int:
    """`[brief] <key>`, or *default* when it is not a whole number 0 or more."""
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return raw

    print(
        f"Warning: [brief] {key} must be a whole number 0 or more, not {raw!r}; using {default}",
        file=sys.stderr,
    )
    return default


def _vaults(raw: object) -> tuple[Path, ...]:
    """`[brief] vaults`, reporting and skipping anything that is not a directory."""
    if not isinstance(raw, list):
        if raw is not None:
            print(
                f"Warning: [brief] vaults must be a list of directories, not {type(raw).__name__}",
                file=sys.stderr,
            )
        return ()

    for root in raw:
        if not isinstance(root, str) or not root:
            print(f"Warning: [brief] vaults: ignoring {root!r}", file=sys.stderr)
    return tuple(Path(root).expanduser() for root in raw if isinstance(root, str) and root)


def _paths(raw: object) -> tuple[Path, ...]:
    """A list of path strings with `~` expanded; anything else is reported and dropped."""
    entries = raw if isinstance(raw, list) else [raw]
    for entry in entries:
        if not isinstance(entry, str) or not entry:
            print(
                f"lemonaid: [tmux-session] codex_writable_roots: ignoring {entry!r}",
                file=sys.stderr,
            )

    return tuple(Path(e).expanduser() for e in entries if isinstance(e, str) and e)


def _templates(raw: dict[str, Any]) -> dict[str, list[str]]:
    """`[tmux-session.templates]`, with a string `default` resolved to the template it names.

    A `default` naming a missing template, or itself, is reported and dropped, so
    that a launch without `--harness` fails rather than starting the wrong lemon.
    """
    templates = {name: windows for name, windows in raw.items() if isinstance(windows, list)}
    alias = raw.get("default")
    if not isinstance(alias, str):
        return templates

    if alias == "default" or alias not in templates:
        reason = "names itself" if alias == "default" else "names no template"
        print(
            f"Error: [tmux-session.templates] default = {alias!r} {reason};"
            f" templates are: {', '.join(templates) or '(none)'}",
            file=sys.stderr,
        )
        return templates

    return {**templates, "default": templates[alias]}


def _local_time(key: str, raw: object, default: dt.time) -> dt.time:
    """A TOML local time or an "HH:MM" string; anything else, an offset included, is reported and gives *default*."""
    if raw is None:
        return default

    try:
        parsed = raw if isinstance(raw, dt.time) else dt.time.fromisoformat(str(raw))
    except ValueError:
        parsed = None
    if parsed is None or parsed.tzinfo is not None:
        print(f"lemonaid: [inbox] {key}: ignoring {raw!r}, not a local HH:MM", file=sys.stderr)
        return default

    return parsed


def _snooze_presets(raw: object) -> tuple[str, ...]:
    """The presets `snooze_time` can read; others are reported, and none at all gives the defaults."""
    if raw is None:
        return InboxConfig.snooze_presets

    entries = raw if isinstance(raw, list) else [raw]
    presets = tuple(
        entry.strip()
        for entry in entries
        if isinstance(entry, str)
        and snooze_time.parse_wake(entry, 0.0, snooze_time.DEFAULT_DAY_START) is not None
    )
    for entry in entries:
        if not isinstance(entry, str) or entry.strip() not in presets:
            print(f"lemonaid: [inbox] snooze_presets: ignoring {entry!r}", file=sys.stderr)

    return presets or InboxConfig.snooze_presets


def _parse_config(data: dict[str, Any]) -> Config:
    """Parse config dict into Config object."""
    handlers = data.get("handlers", {})

    wezterm_data = data.get("wezterm", {})
    wezterm = WeztermConfig(
        resolve_pane=wezterm_data.get("resolve_pane", "tty"),
    )

    tmux_session_data = data.get("tmux-session", {})
    tmux_session_defaults = TmuxSessionConfig()
    tmux_session = TmuxSessionConfig(
        templates=_templates(tmux_session_data.get("templates", {})),
        shapes=launch_config.parse_shapes(tmux_session_data.get("shapes", {})),
        launch=launch_config.parse(data.get("launch", {})),
        resume_window=tmux_session_data.get("resume_window", 0),
        harness_window=tmux_session_data.get("harness_window"),
        codex_writable_roots=_paths(tmux_session_data.get("codex_writable_roots", [])),
        scratch_position=tmux_session_data.get(
            "scratch_position", tmux_session_defaults.scratch_position
        ),
        scratch_height=tmux_session_data.get(
            "scratch_height", tmux_session_defaults.scratch_height
        ),
        scratch_width=tmux_session_data.get("scratch_width", tmux_session_defaults.scratch_width),
        scratch_view=tmux_session_data.get("scratch_view", tmux_session_defaults.scratch_view),
        follow_scratch=tmux_session_data.get("follow_scratch", False),
        autosave_scratch_size=tmux_session_data.get("autosave_scratch_size", False),
        grove_brings_follow_pane=bool(tmux_session_data.get("grove_brings_follow_pane", False)),
        popup_margin=max(0, int(tmux_session_data.get("popup_margin", 0))),
    )

    tmux_window_data = data.get("tmux-window", {})
    named_processes = tmux_window_data.get("named_processes", ())
    tmux_window = TmuxWindowConfig(
        named_processes=tuple(
            name.strip() for name in named_processes if isinstance(name, str) and name.strip()
        )
        if isinstance(named_processes, list)
        else (),
        lemon_label=_lemon_label(tmux_window_data.get("lemon_label", "")),
    )

    tui_data = data.get("tui", {})
    if "attention_statuses" in tui_data:
        print(
            "Warning: tui.attention_statuses is replaced by attention = true on a"
            " [[brief.statuses]] entry; see `lemonaid brief statuses`",
            file=sys.stderr,
        )
    keybindings_data = tui_data.get("keybindings", {})
    # Use dataclass defaults for any unspecified keybindings
    defaults = KeybindingsConfig()
    keybindings = KeybindingsConfig(
        **{
            field: keybindings_data.get(field, getattr(defaults, field))
            for field in defaults.__dataclass_fields__
        }
    )
    for warning in keys.conflicts(keybindings):
        print(f"Warning: [tui.keybindings] {warning}", file=sys.stderr)
    tui = TuiConfig(
        transparent=tui_data.get("transparent", False),
        refresh_interval=tui_data.get("refresh_interval", 0.33),
        card_unread_style=tui_data.get("card_unread_style", "dot"),
        card_fields=_card_fields(tui_data.get("card_fields")),
        brief_status=tui_data.get("brief_status", False),
        mid_turn_working=tui_data.get("mid_turn_working", False),
        brief_names_in_inbox=tui_data.get("brief_names_in_inbox", False),
        project_name_colors=tui_data.get("project_name_colors", False),
        group_colors=_group_colors(tui_data.get("group_colors")),
        active_row_color=tui_data.get("active_row_color"),
        inactive_row_color=tui_data.get("inactive_row_color"),
        fold_statuses=[
            {"waiting": "idle", "working": "active"}.get(status, status)
            for status in tui_data.get("fold_statuses", [])
        ],
        group_lead_first=tui_data.get("group_lead_first", True),
        focus_color=tui_data.get("focus_color", "#2bd9cf"),
        grove_pan_columns=max(1, int(tui_data.get("grove_pan_columns", 2))),
        grove_pan_rows=max(1, int(tui_data.get("grove_pan_rows", 1))),
        grove_big_trees=bool(tui_data.get("grove_big_trees", False)),
        grove_packhouse=bool(tui_data.get("grove_packhouse", False)),
        grove_trees=_grove_trees(tui_data.get("grove_trees", "citrus")),
        grove_first_block=min(1, max(0, int(tui_data.get("grove_first_block", 0)))),
        grove_number_hold_days=max(0.0, float(tui_data.get("grove_number_hold_days", 5.0))),
        grove_pulse_seconds=max(0.5, float(tui_data.get("grove_pulse_seconds", 4.5))),
        unread_half_life_hours=max(0.01, float(tui_data.get("unread_half_life_hours", 2.0))),
        grove_window_opacity=min(1.0, max(0.2, float(tui_data.get("grove_window_opacity", 1.0)))),
        grove_window_crowns_on_top=bool(tui_data.get("grove_window_crowns_on_top", True)),
        grove_window_paths=bool(tui_data.get("grove_window_paths", False)),
        status_pulse_seconds=max(0.0, float(tui_data.get("status_pulse_seconds", 10.0))),
        grove_flip_key=_grove_flip_key(tui_data.get("grove_flip_key", ";")),
        grove_flip=_grove_flip(tui_data.get("grove_flip", "hold")),
        grove_window_cover_share=min(
            1.0, max(0.0, float(tui_data.get("grove_window_cover_share", 0.1)))
        ),
        grove_select_key=_grove_select_key(
            tui_data.get("grove_select_key", "tab"), str(tui_data.get("grove_flip_key", ";"))
        ),
        unfocused_dim=_unfocused_dim(tui_data.get("unfocused_dim", "off")),
        double_activate_focus=tui_data.get("double_activate_focus", False),
        double_activate_ms=tui_data.get("double_activate_ms", 400),
        show_loop_stalls=tui_data.get("show_loop_stalls", False),
        notes=_notes(tui_data.get("notes")),
        keybindings=keybindings,
        backend_labels=tui_data.get("backend_labels", {}),
        context_threshold=context_use.parse_thresholds(tui_data.get("context_threshold")),
    )

    brief_data = data.get("brief", {})
    brief = BriefConfig(
        pr_state=brief_data.get("pr_state", ""),
        pr_url=brief_data.get("pr_url", ""),
        name=brief_data.get("name", ""),
        name_idle_days=_idle_days(brief_data.get("name_idle_days", 14)),
        archive_idle_days=_idle_days(brief_data.get("archive_idle_days", 14), "archive_idle_days"),
        archive_sweep_max=_count(
            brief_data.get("archive_sweep_max", BriefConfig.archive_sweep_max),
            "archive_sweep_max",
            BriefConfig.archive_sweep_max,
        ),
        vaults=_vaults(brief_data.get("vaults")),
        summary_open=tuple(
            status_registry.canonical(str(s).lower())
            for s in brief_data.get("summary_open", BriefConfig.summary_open)
        ),
        summary_long=_idle_days(brief_data.get("summary_long", 300), "summary_long"),
        responsible_parties=tuple(str(p) for p in brief_data.get("responsible_parties", ())),
        statuses=status_registry.parse(brief_data.get("statuses")),
    )

    inbox_data = data.get("inbox", {})
    inbox = InboxConfig(
        close_search_on_switch=inbox_data.get("close_search_on_switch", True),
        auto_read=auto_read.compile_patterns(inbox_data.get("auto_read")),
        day_starts=_local_time("day_starts", inbox_data.get("day_starts"), InboxConfig.day_starts),
        snooze_day_starts=_local_time(
            "snooze_day_starts",
            inbox_data.get("snooze_day_starts"),
            InboxConfig.snooze_day_starts,
        ),
        snooze_presets=_snooze_presets(inbox_data.get("snooze_presets")),
        arrange=inbox_data.get("arrange", ""),
        arrange_may_fold_unread=inbox_data.get("arrange_may_fold_unread", False),
        ungrouped_first=inbox_data.get("ungrouped_first", True),
        openers=openers.parse(inbox_data.get("openers", {})),
        stall_minutes=float(inbox_data.get("stall_minutes", InboxConfig.stall_minutes)),
    )

    openclaw_data = data.get("openclaw", {})
    openclaw = OpenclawConfig(
        remote_host=openclaw_data.get("remote_host"),
    )

    backends_data = data.get("backends", {})
    backends = {}
    for name, bd in backends_data.items():
        if not isinstance(bd, dict):
            continue

        submit_key = bd.get("submit_key", "Enter")
        if submit_key not in ("Enter", "C-Enter"):
            print(
                f"Warning: [backends.{name}] submit_key must be Enter or C-Enter",
                file=sys.stderr,
            )
            submit_key = "Enter"
        backends[name] = BackendConfig(
            resume_command=bd.get("resume_command", ""), submit_key=submit_key
        )

    places_data = data.get("places", {})
    places = PlacesConfig(
        protected_sessions=tuple(places_data.get("protected_sessions", ())),
        roots=[
            PlaceRoot(
                path=Path(rd["path"]).expanduser(),
                name=rd.get("name", ""),
                list=rd.get("list", ""),
                path_of=rd.get("path_of", ""),
                create=rd.get("create", ""),
                destroy=rd.get("destroy", ""),
                inspect=rd.get("inspect", ""),
                open_prs=rd.get("open_prs", ""),
                project_name=rd.get("project_name", ""),
                claude_trust=rd.get("claude_trust") is True,
                protected=tuple(rd["protected"]) if "protected" in rd else PlaceRoot.protected,
            )
            for rd in places_data.get("roots", [])
            if isinstance(rd, dict) and rd.get("path")
        ],
    )

    return Config(
        handlers=handlers,
        wezterm=wezterm,
        tmux_session=tmux_session,
        tmux_window=tmux_window,
        tui=tui,
        brief=brief,
        inbox=inbox,
        openclaw=openclaw,
        backends=backends,
        places=places,
        watch=watch_config.parse(data.get("watch", {}), data),
        usage=settings.parse(data.get("usage", {})),
        messages=messages_config.parse(data.get("messages", {})),
        po_box=po_box_config.parse(data.get("po-box", {})),
        docs=docs_config.parse(data.get("docs", {})),
        skill_sources=source_config.parse(data.get("skills", {})),
        tasks=tasks_config.parse(data.get("tasks", {})),
        restore=restore_config.parse(data.get("restore", {})),
        codex=codex_config.parse(data.get("codex", {})),
        stand=stand_config.parse(data.get("stand", {}), "web" in data),
        rules=rules_config.parse(data.get("rules", {})),
    )


def ensure_config_exists() -> Path:
    """Ensure the config file exists, creating with defaults if needed."""
    config_path = get_config_path()

    if not config_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(get_default_config())

    return config_path
