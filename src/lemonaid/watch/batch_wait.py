"""Reread subscriptions while waiting and deliver every pending source in one wake."""

import datetime
import queue
import threading
import time
from collections import abc
from pathlib import Path

from .. import po_box, slots
from ..brief import identity, po_box_switch
from ..config import get_config_path, load_config
from ..log import get_logger
from ..messages import receipts, steered, store
from . import (
    clip,
    delivery,
    doc_version,
    notes,
    pr_roles,
    scouts,
    subscription_state,
    turns,
    waits,
)

_CHILDREN_EVERY = 10.0  # seconds between rereads of the children's PRs

_log = get_logger("watch.batch_wait")


def _messages(
    mailbox: Path,
    boxes: tuple[Path, ...],
    judge: po_box.verdict.Judge,
    held_days: int,
    policy: str,
) -> list[tuple[Path, str, Path | None]]:
    """Pending mail as (path, text, where a PO box message is kept once read), judged afresh
    under the caller's receive lock. A PO box message whose name repeats one earlier in the
    batch, from another shared folder, waits for the next pass, when the first one's record
    shows it as a copy."""
    first: dict[str, Path] = {}
    for box in boxes:
        for path in [
            *po_box.inbox.pending(box),
            *po_box.inbox.released(box, held_days, judge, policy, mailbox),
        ]:
            first.setdefault(path.name, path)
    return [
        *(
            (path, path.read_text(), None)
            for path in sorted(mailbox.glob("*.md"))
            if path.is_file() and not path.is_symlink()
        ),
        *(
            (path, *po_box.inbox.labeled(path, name, judge))
            for path, name in po_box.inbox.destinations(first.values()).items()
        ),
    ]


def _changed_at(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


_HEADLINE_LABELS = 3
_HEADLINE_WIDTH = 110


def _from(body: str) -> str:
    """Who sent a mailbox message: the capitalized word of its `From:` line, or what it says."""
    sender = body.partition("\n")[0].removeprefix("From:").partition(" (")[0].strip()
    return next((part for part in sender.split(".") if part[:1].isupper()), sender)


def _fallback(source: str) -> str:
    return f"{source.partition(':')[0]} event"


def _headline(labels: list[str]) -> str:
    """The first line of a pushed batch, naming its events in a few words."""
    shown = "; ".join(labels[:_HEADLINE_LABELS])
    more = len(labels) - _HEADLINE_LABELS
    line = shown + (f" (+{more} more)" if more > 0 else "")
    return line if len(line) <= _HEADLINE_WIDTH else line[: _HEADLINE_WIDTH - 3] + "..."


def _source(message: Path, mailbox: Path) -> str:
    return "mailbox" if message.parent == mailbox else "po-box"


def _steered_mail(messages: list[tuple[Path, str, Path | None]], mailbox: Path) -> tuple[str, ...]:
    """The IDs of every mailbox message in a batch that holds urgent mail, which goes into
    a running turn whole; () when none is urgent."""
    mail = [(path, body) for path, body, _ in messages if _source(path, mailbox) == "mailbox"]
    if not any(store.urgent(body) for _, body in mail):
        return ()

    return tuple(receipts.message_id(path) for path, _ in mail)


def _unhanded(
    messages: list[tuple[Path, str, Path | None]], mailbox: Path
) -> list[tuple[Path, str, Path | None]]:
    """*messages* less the mail an earlier batch already steered (`steered.handed`), which
    is moved to done/ instead: its claim failed after the handoff."""
    handed = {
        path
        for path, _, _ in messages
        if _source(path, mailbox) == "mailbox" and steered.handed(receipts.message_id(path))
    }
    for path in handed:
        store.mark_done(path)
    return [message for message in messages if message[0] not in handed]


def _reconcile(
    running: dict[tuple, scouts.Scout],
    specs: dict,
    pending: list[scouts.Pending],
    root: Path,
    writer: str,
    output: "queue.Queue[scouts.Pending]",
    signatures: tuple[str, ...],
    notes: notes.Reader,
    pacing: waits.Waits,
    detected: threading.Event,
    latest_turn: turns.Turns | None,
) -> list[scouts.Pending]:
    for key in list(running):
        if key not in specs or running[key].spec != specs[key]:
            retired = running.pop(key)
            _log.info("replacing [%s]: its subscription changed or ended", retired.spec.source)
            retired.stop()
            with slots.yielded():
                retired.thread.join(timeout=1)
            pending = [p for p in pending if p.source != retired.spec.source]
    for key, spec in specs.items():
        if key not in running:
            scout = scouts.Scout(
                spec, root, writer, output, signatures, notes, pacing, detected, latest_turn
            )
            _log.info("watching [%s]", spec.source)
            running[key] = scout
            scout.thread.start()
    return pending


def _collect(
    output: "queue.Queue[scouts.Pending]",
    running: dict[tuple, scouts.Scout],
    pending: list[scouts.Pending],
) -> bool:
    arrived = False
    while True:
        try:
            event = output.get_nowait()
        except queue.Empty:
            break
        if event.owner and running.get(event.owner.spec.key) is not event.owner:
            event.acknowledged.set()
            continue

        _log.info("detected [%s]", event.source)
        pending.append(event)
        arrived = True
    for event in list(pending):
        if (
            event.owner
            and event.owner.spec.kind == "doc"
            and doc_version.of(Path(event.owner.spec.target[0])) != event.doc_version
        ):
            _log.info(
                "discarded [%s] detected %.1fs ago: the doc changed before delivery",
                event.source,
                time.time() - event.detected,
            )
            event.owner.stop()
            event.acknowledged.set()
            with slots.yielded():
                event.owner.thread.join(timeout=1)
            running.pop(event.owner.spec.key, None)
            pending.remove(event)
    return arrived


def wait(
    path: Path,
    mailbox: Path,
    root: Path,
    writer: str,
    deliver: delivery.Deliver,
    still_attached: abc.Callable[[], bool],
    *,
    cwd: Path,
    interval: float = 0.5,
    quiet: float = 2,
    notes: notes.Reader = notes.none,
    restart_requested: abc.Callable[[], bool] = lambda: False,
    beat: abc.Callable[[], None] = lambda: None,
    pacing: waits.Waits = waits.TIMERS,
    harness: tuple[abc.Iterable[Path], abc.Iterable[int]] = ((), ()),
    latest_turn: turns.Turns | None = None,
    edits_by_turn: bool = False,
) -> bool:
    """Deliver one batch; True instead when a restart was requested.

    Cursors advance only on delivery, so the restarted waiter detects again whatever was
    pending, and undelivered mailbox messages stay on disk for it. With nothing pending, a
    loop with event *pacing* sleeps until its brief, mailbox, a detector or the *harness* files
    and pids change, or `waits.idle` passes. With *latest_turn*, nothing is delivered while the
    lemon is mid-turn; what arrives meanwhile goes in the next batch. With *edits_by_turn* too, a
    doc's body change seen during a turn counts as the lemon's own edit. A caller inside
    `pacing.slots` has its slot given up while the loop sleeps, and gives it up in *deliver*.
    """
    config = load_config()
    vaults = tuple(config.brief.vaults)
    read_subscriptions = subscription_state.reader(
        path, root, cwd, mailbox.name, vaults, config.watch.pr.link_nudge
    )
    wordy = identity.brief_name(mailbox.name) or mailbox.name
    signatures = tuple(f"{role} ({wordy})" for role in ("Author", "Reviewer", "Parent", "Lead"))
    output: queue.Queue[scouts.Pending] = queue.Queue()
    running: dict[tuple, scouts.Scout] = {}
    pending: list[scouts.Pending] = []
    wake = threading.Event()
    config_file = get_config_path()
    unwatch = pacing.watch([path, mailbox, config_file, *harness[0]], harness[1], wake)
    boxes: tuple[Path, ...] = ()
    config_at, settings = _changed_at(config_file), config.po_box
    judge = po_box.verdict.judge(settings, mailbox, po_box.github_keys.from_github)
    policy = po_box.verdict.policy(settings)
    unwatch_boxes = pacing.watch([], [], wake)
    since, last_messages = 0.0, ()
    children: frozenset[tuple[str, ...]] = frozenset()
    children_at = -_CHILDREN_EVERY
    try:
        while still_attached():
            beat()
            if (at := _changed_at(config_file)) != config_at:
                config_at, settings = at, load_config(config_file).po_box
                judge = po_box.verdict.judge(settings, mailbox, po_box.github_keys.from_github)
                policy = po_box.verdict.policy(settings)
            inboxes = tuple(
                card.inbox
                for card in po_box_switch.keep(
                    path, mailbox, settings, datetime.datetime.now(datetime.UTC)
                )
            )
            if inboxes != boxes:
                unwatch_boxes()
                boxes = inboxes
                unwatch_boxes = pacing.watch(list(boxes), [], wake)
            if time.monotonic() - children_at >= _CHILDREN_EVERY:
                children, children_at = (
                    pr_roles.children_author(mailbox.name, cwd, vaults),
                    time.monotonic(),
                )
            listed, problem = read_subscriptions(children)
            specs = {s.key: s for s in listed}
            if not problem:
                pending = [p for p in pending if p.source != "brief"]
            elif not any(p.message == problem for p in pending):
                pending = [p for p in pending if p.source != "brief"]
                pending.append(scouts.Pending("brief", problem))
                since = time.monotonic()
            pending = _reconcile(
                running,
                specs,
                pending,
                root,
                writer,
                output,
                signatures,
                notes,
                pacing,
                wake,
                latest_turn if edits_by_turn else None,
            )
            if _collect(output, running, pending):
                since = time.monotonic()
            if restart_requested():
                return True

            with store.receive_lock(mailbox, wait=False) as held:
                messages = (
                    _unhanded(
                        _messages(mailbox, boxes, judge, settings.keep_held_days, policy), mailbox
                    )
                    if held
                    else []
                )
                names = tuple(p.name for p, _, _ in messages)
                if names != last_messages:
                    last_messages, since = names, time.monotonic()
                armed = all(
                    s.ready.is_set() or any(p.source == s.spec.source for p in pending)
                    for s in running.values()
                )
                busy = bool(pending or messages)  # a detector that becomes ready wakes the loop
                if (
                    (pending or messages)
                    and armed
                    and time.monotonic() - since >= quiet
                    and turns.idle(latest_turn)
                ):
                    _log.info(
                        "delivering to %s: %s",
                        mailbox.name,
                        ", ".join(
                            [
                                *(f"[{p.source}] {time.time() - p.detected:.1f}s" for p in pending),
                                *(
                                    f"[{_source(m, mailbox)}] {time.time() - m.stat().st_mtime:.1f}s"
                                    for m, _, _ in messages
                                ),
                            ]
                        ),
                    )
                    deliver(
                        delivery.Labeled(
                            "\n\n".join(
                                clip.share(
                                    [
                                        *(f"[{p.source}] {p.message}" for p in pending),
                                        *(
                                            f"[{_source(m, mailbox)}] {body.rstrip()}"
                                            for m, body, _ in messages
                                        ),
                                    ]
                                )
                            ),
                            _headline(
                                [
                                    *(p.label or _fallback(p.source) for p in pending),
                                    *(
                                        f"mail from {_from(body)}"
                                        if _source(m, mailbox) == "mailbox"
                                        else "PO box mail"
                                        for m, body, _ in messages
                                    ),
                                ]
                            ),
                            sum(p.events for p in pending) + len(messages),
                            any(p.comments for p in pending),
                            _steered_mail(messages, mailbox),
                        )
                    )
                    for message, body, kept in messages:
                        if kept is None:
                            store.mark_done(message)
                        else:
                            try:
                                po_box.inbox.claim(
                                    message, mailbox, settings.keep_read_days, body, kept
                                )
                            except OSError as error:
                                _log.warning(
                                    "delivered %s but can't mark it read: %s", message, error
                                )
                    for event in pending:
                        if event.source == "brief":
                            subscription_state.remember(root, event.message)
                        event.delivered = True
                        event.acknowledged.set()
                    # Let detectors finish writing their delivered cursors before releasing the waiter.
                    for scout in running.values():
                        scout.stop()
                    deadline = time.monotonic() + 35
                    with slots.yielded():
                        for scout in running.values():
                            scout.thread.join(timeout=max(0, deadline - time.monotonic()))
                    return False
            with slots.yielded():
                wake.wait(waits.sleep_for(pacing, interval, busy))
            wake.clear()
        return False
    finally:
        unwatch()
        unwatch_boxes()
        for scout in running.values():
            scout.stop()
        for event in pending:
            event.acknowledged.set()
        deadline = time.monotonic() + 1
        with slots.yielded():
            for scout in running.values():
                scout.thread.join(timeout=max(0, deadline - time.monotonic()))
