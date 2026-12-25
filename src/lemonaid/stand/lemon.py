"""A lemon's page in the web grove: its brief, its conversation, and a box to talk to it.

Typed text goes in through the lemon's front end (`FrontEnd.prompt`), which its harness records
as its user's words. Where the front end can't type, the text goes as mail, which the lemon
reads as a message rather than as its user.
"""

import getpass
import os
import time
from collections import abc
from pathlib import Path

from .. import conversation, groups, status_registry
from ..brief import attached, family, identity, pr, render, target
from ..config import Config, brief_statuses
from ..doc_plugins import configured
from ..front_end import interface, location, openclaw_chat, pick, reach
from ..grove import model
from ..grove.draw import colors
from ..harness import askers, switchers
from ..harness.openclaw import failures, gateway, sessions
from ..inbox import db, pins, turns, unreachable
from ..messages import tell_delivery
from ..pages import state, store
from ..pages.comments import log
from ..send_file import log as sent_log
from . import (
    attachments,
    brief_asks,
    brief_page,
    drafts,
    models,
    questions,
    sent_attachments,
    status_line,
    vault_notes,
)

LIMIT = 200  # messages a page shows, with the tool calls among them
MAIL = "mail"

_HOW = {
    "tmux": "Types into its tmux pane as you.",
    "wezterm": "Types into its WezTerm pane as you.",
    "openclaw-chat": "Sends through OpenClaw chat as you.",
    MAIL: "Sends mail, which it reads as a message, not as you.",
}


def _front_end(row: db.Notification) -> tuple[str, interface.FrontEnd | None]:
    name = location.of(row.metadata, row.switch_source).front_end
    return name, pick.named(name)


def _named(session_key: str) -> str:
    """The name of the lemon on another OpenClaw session."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, sessions.channel(session_key), unread_only=False)
    return (row.name if row else "") or "the session that started it"


def _transcript(row: db.Notification) -> Path:
    return Path(str(row.metadata.get("transcript_path") or row.metadata.get("session_path") or ""))


def _mark(row: db.Notification) -> str:
    """What changes whenever the lemon's conversation does, much cheaper to learn than the
    conversation. Raises OSError when it can't be learned."""
    if row.channel.startswith(sessions.PREFIX):
        key = sessions.session_key(row.channel)
        failed = failures.read(key)
        return (
            f"{conversation.openclaw.mark(key, sessions.cli())}:{failed[-1].at_ms if failed else 0}"
        )

    found = _transcript(row).stat()
    return f"{found.st_mtime_ns}:{found.st_size}"


def _conversation(row: db.Notification) -> list[conversation.entry.Entry]:
    """Raises OSError when the harness's record can't be read."""
    if row.channel.startswith(sessions.PREFIX):
        return conversation.openclaw.read(
            sessions.session_key(row.channel), sessions.cli(), LIMIT, _named
        )

    if row.channel.startswith("claude:"):
        return conversation.claude.read(Path(str(row.metadata.get("transcript_path") or "")), LIMIT)

    if row.channel.startswith("codex:"):
        return conversation.codex.read(Path(str(row.metadata.get("session_path") or "")), LIMIT)

    raise OSError(f"lemonaid can't read a conversation on {row.channel}")


def _unreachable(row: db.Notification, found: interface.FrontEnd | None) -> str:
    """Why nothing sent from the page could reach *row*'s lemon, or "" when it can be typed
    into or mailed."""
    if why := reach.why_not(row, found):
        return why

    if found and found.prompt:
        return ""

    try:
        with db.connect() as conn:
            tell_delivery.resolve(conn, row.channel)
    except (LookupError, ValueError) as error:
        return str(error)

    return ""


def _digest(path: Path) -> str:
    try:
        return vault_notes.digest(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return ""


def _brief(
    row: db.Notification, config: Config, prs: pr.Lookup, width: int
) -> tuple[str, dict, render.Section | None]:
    """(path, parts, its lemon's section) of *row*'s brief as the inbox's brief pane draws it
    (`brief_page`), with the digest of the text it was drawn from, or "" when the file changed
    while it was drawn, and what in it is from other notes (`brief_asks.drawn`). Without one, the parts are the card the inbox draws for a lemon with no
    brief, and the path and section are empty."""
    now = time.time()
    with db.connect() as conn:
        found = attached.by_channel(conn, [row.channel])
    path = found.get(row.channel)
    if path is None:
        alone = render.without_brief(target.identity(row), "No brief attached.")
        return (
            "",
            brief_page.drawn(render.View("", False, (alone,), ""), now, config.brief.vaults, width),
            None,
        )

    before = _digest(path)
    vaults = tuple(config.brief.vaults)
    shown = family.added(
        render.view(
            target.for_notification(row, found),
            now,
            prs,
            config.places.roots,
            config.brief.vaults,
            render.SummaryPolicy(config.brief.summary_open, config.brief.summary_long),
        )
    )
    own = shown.sections[0] if shown.sections else None
    drawn = brief_page.drawn(shown, now, config.brief.vaults, width)
    notes = brief_asks.drawn(vault_notes.brief_text(row.channel), vaults, configured.plugins())
    return (
        str(path),
        {**drawn, "digest": before if before == _digest(path) else "", "notes": notes},
        own,
    )


def _pages(brief: str) -> list[dict]:
    """The pages of the brief at *brief*, newest first, as the lemon page shows them."""
    if not brief:
        return []

    owner = Path(brief).stem
    return [
        {
            "name": p.name,
            "title": p.title,
            "token": state.token(owner, p.name),
            "changed": str(p.changed),
            "latest": latest,
            "new": store.seen(owner, p.name) != latest,
        }
        for p in store.of(owner)
        for latest in (log.latest(p),)
    ]


def page_seen(token: str, latest: str) -> str:
    """Mark the page at *token* opened as of *latest* (`log.latest`), so no device shows it as new."""
    page = state.by_token(token)
    if not page:
        return "no such page"

    store.see(page.owner, page.name, latest)
    return ""


def group_of(blocks: abc.Iterable[model.Block], channel: str) -> tuple[str, str]:
    """The name and color of the block the grove draws lemon *channel* in, or empty for the block of
    lemons in no group. A home block holds lemons in no group too, so `view` also checks membership."""
    return next(
        (
            (b.name or b.home, b.color)
            for b in blocks
            if (b.name or b.home) and any(m.channel == channel for t in b.trees for m in t.lemons)
        ),
        ("", ""),
    )


def view(
    channel: str,
    config: Config,
    prs: pr.Lookup,
    width: int = brief_page.WIDTH,
    group: tuple[str, str] = ("", ""),
) -> dict:
    """Everything but the conversation, which is slower to read (`talk`), with the brief drawn
    *width* characters wide. *prs* answers a PR's state, as a `pr.Cache` does without waiting.
    *group* is its group's name and color, as `#rrggbb`."""
    name_of_group, color = group
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
        pinned = pins.is_pinned(conn, channel)
        grouped = any(  # as the inbox counts it: by its brief's Lemon-ID, or by its channel
            groups.store.names_of(conn, key)
            for key in (identity.by_channel(conn).get(channel, ""), channel)
        )
    if row is None:
        return {"error": f"No live lemon on {channel}"}

    name, found = _front_end(row)
    how = name if found and found.prompt else MAIL
    path, brief, own = _brief(row, config, prs, max(30, min(200, width)))
    return {
        "channel": channel,
        "name": row.name or channel,
        "brief_path": path,
        "status": own.state if own else "",
        "statuses": status_registry.shown(brief_statuses()),
        "party": own.party if own else "",
        "brief_id": identity.brief_name(own.lemon_id) if own and own.lemon_id else "",
        "pinned": pinned,
        "unread": row.is_unread,
        "group": name_of_group if grouped else "",
        "color": color if grouped else "",
        "ink": colors.ink_on(color) if color and grouped else "",
        "working": turns.mid_turn(row, time.time()),
        "stop": bool(found and found.interrupt),
        "switches": switchers.of(channel) is not None,  # whether `/model` is `models.switch`'s
        "brief": brief,
        "pages": _pages(path),
        "how": how,
        "unreachable": _unreachable(row, found),
        "how_text": _HOW.get(how, f"Types into its {how} terminal as you."),
        "attach": name != openclaw_chat.NAME
        or gateway.held(),  # an OpenClaw lemon's files need a held one
        "question": questions.shown(row, askers.of(row.channel)),
        "line": status_line.of(row, config),
    }


def mark(channel: str) -> str:
    """What changes whenever the lemon's page would: its conversation, its brief's file, or
    whether it is mid-turn or unread."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
        brief = attached.by_channel(conn, [channel]).get(channel)
    if row is None:
        return "gone"

    try:
        talked = _mark(row)
    except OSError as error:
        talked = str(error)
    try:
        written = brief.stat().st_mtime_ns if brief else 0
    except OSError:
        written = 0
    shown = (
        ",".join(
            f"{p.name}:{log.latest(p)}:{store.seen(p.owner, p.name)}" for p in store.of(brief.stem)
        )
        if brief
        else ""
    )
    return f"{talked}{sent_log.mark(channel)}|{written}|{shown}|{turns.mid_turn(row, time.time())}|{row.is_unread}|{unreachable.reason(row)}"


_read: dict[str, tuple[str, list[conversation.entry.Entry]]] = {}  # by channel, with its mark


def _unless_unchanged(row: db.Notification) -> list[conversation.entry.Entry]:
    """The conversation as last read while its mark is the same: a page asks every few seconds,
    and a busy OpenClaw session's conversation is megabytes to read back."""
    try:
        now = _mark(row)
    except OSError:
        return _conversation(row)

    kept = _read.get(row.channel)
    if kept and kept[0] == now:
        return kept[1]

    entries = _conversation(row)
    _read[row.channel] = (now, entries)
    return entries


def entries(channel: str) -> list[conversation.entry.Entry]:
    """The lemon's conversation as last read, or nothing when it can't be."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    try:
        return sent_log.merged(channel, _unless_unchanged(row)) if row else []
    except OSError:
        return sent_log.merged(channel, [])


def talk(channel: str) -> dict:
    """The lemon's conversation, or why it can't be read."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return {"error": f"No live lemon on {channel}"}

    try:
        entries, problem = sent_log.merged(channel, _unless_unchanged(row)), ""
        if row.channel.startswith(sessions.PREFIX):
            entries = conversation.openclaw.with_failures(
                entries, sessions.session_key(row.channel)
            )
    except OSError as error:
        entries, problem = sent_log.merged(channel, []), str(error)
    shown, kept = sent_attachments.of(channel, entries)
    return {
        "entries": shown,
        "kept": kept,  # attachment ids the page may link
        "conversation_problem": problem,
        "news": row.created_at,  # the report this conversation answers, for `read`
    }


def _mail(channel: str, text: str) -> str:
    sender = f"{os.environ.get('USER') or getpass.getuser()} (web grove)"
    try:
        with db.connect() as conn:
            to = tell_delivery.resolve(conn, channel)
        delivered = tell_delivery.deliver(to, text, sender, wake_it=False)
    except (LookupError, ValueError) as error:
        return str(error)

    return "" if delivered.will_read else delivered.line or "queued, but it may not read it soon"


def say(channel: str, text: str, config: Config, attached: abc.Sequence[str] = ()) -> str:
    """Put *text* and the files *attached* names (`attachments`) into the lemon on *channel*, as
    mail only where its front end can't type. An OpenClaw session gets the files themselves;
    any other lemon, their paths on this machine. Returns why it couldn't, or ""."""
    files = attachments.found(attached)
    if isinstance(files, str):
        return files

    if not text.strip() and not files:
        return "nothing to send"

    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return f"No live lemon on {channel}"

    if models.switching(channel):
        return "its model is being switched; send this again in a moment"

    _, found = _front_end(row)
    if why := reach.why_not(row, found):
        return why

    if not (found and found.prompt):
        return _mail(channel, attachments.as_text(text, files))

    if found.typed:
        problem = found.typed(row, config, text, files)
    else:
        body = attachments.as_text(text, files)
        problem = found.prompt(row, config, body)
        # Mail only for a terminal's refusal. A draft stays, for the user to clear.
        if problem and not drafts.of(channel):
            if not (unmailed := _mail(channel, body)):
                return ""

            return f"{problem}; and it can't be mailed: {unmailed}"

    if not problem:  # answering it read it, and an unread lemon never shows mid-turn
        with db.connect() as conn:
            db.mark_all_read_for_channel(conn, channel)
    return problem


def set_read(channel: str, read: bool) -> str:
    """Mark the lemon read or unread by hand; returns why it couldn't, or "". Unread keeps its
    age, as the inbox's mark-unread does, and neither one is news a device is pushed."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
        if row is None:
            return f"No live lemon on {channel}"

        if read:
            db.mark_all_read_for_channel(conn, channel)
        elif row.is_read:
            db.mark_unread(conn, row.id)
    return ""
