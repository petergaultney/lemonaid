"""A PR detector can retire after reporting a terminal state."""

import time
from collections import abc
from pathlib import Path

from .. import pr_states, pr_url, watch_config
from ..config import load_config
from ..launch import end
from ..log import get_logger
from . import (
    failure_state,
    github_failures,
    own_edits,
    own_pushes,
    pr_activity,
    pr_events,
    pr_poller,
    pr_wait,
    roles,
    subscriptions,
)

_log = get_logger("watch.scouts")
FINISHED = object()


def open_pr(
    spec: subscriptions.Subscription,
    root: Path,
    directory: Path,
    me: str,
    writer: str,
    deliver: abc.Callable[[str], bool],
    signatures: tuple[str, ...],
) -> abc.Callable[[], object]:
    repo, number = spec.target
    stem = pr_wait.state_stem(directory, repo, int(number), me)
    reported = pr_events.reported_state(stem)
    # a mention that closed before this lemon first saw it is old news
    finished = reported == "MERGED" or (
        spec.role == roles.MENTION
        and (reported == "CLOSED" or (not reported and pr_states.is_finished(repo, number)))
    )
    if finished:
        return lambda: FINISHED

    settings = load_config().watch
    trusted = watch_config.logins_on(settings.pr.trusted_commenters, pr_url.HOST)
    wake = roles.wake(spec.role or roles.AUTHOR, settings.roles)
    if writer:
        own_pushes.register(own_edits.root(), writer)
    head, retry_at = spec.head, 0.0
    failed = failure_state.path(root, spec, "github")

    def pr() -> object:
        nonlocal head, finished, retry_at
        if finished:
            return FINISHED

        if time.monotonic() < retry_at:
            return

        pr_poller.interested(
            repo, int(number), root.name, comments=spec.comments and roles.COMMENTS in wake
        )
        snapshot = pr_activity.fetch(
            repo,
            int(number),
            (spec.me, *spec.legacy, *signatures),
            skip_outdated=spec.skip_outdated,
            skip_resolved=spec.skip_resolved,
            no_wait_checks=settings.pr.no_wait_checks,
            source=pr_poller.read,
        )
        if snapshot is None:
            _log.warning("Cannot read GitHub for %s#%s", repo, number)
            retry_at = time.monotonic() + github_failures.failed(
                root,
                failed,
                f"{repo}#{number}",
                deliver,
                spec.interval,
                settings.github_debounce,
                reports=bool(wake - {roles.STATE}),
            )
            return

        github_failures.recovered(root, failed, deliver)
        pr_states.record(repo, number, snapshot.state)
        pr_events.poll(
            stem,
            int(number),
            snapshot,
            deliver,
            head=head if not stem.with_suffix(".head.json").exists() else "",
            comments=spec.comments,
            ci=spec.ci,
            own_head=lambda value: own_pushes.is_own(own_edits.root(), writer, value),
            trusted=trusted,
            wake=wake,
            mentioned=spec.mentioned,
            repo=repo,
            ending=lambda: end.hint.lines(root.name, f"https://{pr_url.HOST}/{repo}/pull/{number}"),
        )
        head = ""
        # a closed PR can reopen, so it is still read unless the brief only links to it
        finished = snapshot.state == "MERGED" or (
            spec.role == roles.MENTION and snapshot.state == "CLOSED"
        )
        return FINISHED if finished else None

    return pr
