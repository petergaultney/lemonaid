"""Configurable review-thread filters, role wake lists, GitHub outage debounce, document
plugins and watch sources for watchers."""

import re
import sys
from collections import abc
from dataclasses import dataclass, field

from .doc_plugins import plugin
from .plugins import command
from .sources import plugin as source_plugin
from .watch import roles


@dataclass
class PrConfig:
    skip_outdated: bool = False
    skip_resolved: bool = False
    link_nudge: bool = True  # ask about a brief's PR links when they merge or close
    trusted_commenters: frozenset[str] = frozenset()  # "host/login", see _qualified
    no_wait_checks: tuple[re.Pattern[str], ...] = ()  # see _no_wait_checks


@dataclass
class WatchConfig:
    pr: PrConfig = field(default_factory=PrConfig)
    roles: dict[str, frozenset[str]] = field(default_factory=dict)  # see watch/roles.py
    github_debounce: float = 600.0  # seconds GitHub must stay unreachable before a lemon hears
    reconcile: bool = True  # see watch/reconcile.py
    doc_plugins: tuple[command.Plugin, ...] = field(default_factory=plugin.defaults)
    sources: tuple[source_plugin.Source, ...] = field(default_factory=source_plugin.defaults)


# `lemonaid watch` subcommands of lemonaid's own, which no source may be named
OWN_KINDS = frozenset(
    {
        *("doc", "file", "command", "pr", "repo", "reviews", "mentions", "notifications"),
        *("briefs", "openclaw", "notes", "reconcile", "stop", "restart", "host"),
    }
)


_CASELESS_HOSTS = frozenset({"github.com"})  # hosts whose logins are unique regardless of case


def _qualified(entry: str) -> str:
    """`host/login`, or "" for an entry not written that way; a caseless host's login is lowercased."""
    host, _, login = entry.rpartition("/")
    if not host or not login or ":" in host or "/" in host:
        return ""

    host = host.lower()
    return f"{host}/{login.lower() if host in _CASELESS_HOSTS else login}"


def logins_on(trusted: abc.Iterable[str], host: str) -> frozenset[str]:
    """The trusted logins on *host*, as that host's comments name them."""
    entries = (entry.rpartition("/") for entry in trusted)
    return frozenset(login for on, _, login in entries if on == host)


def _roles(data: object) -> dict[str, frozenset[str]]:
    if not isinstance(data, dict):
        print("Warning: [watch.roles] must be a table of roles", file=sys.stderr)
        return {}

    found = {}
    for role, table in data.items():
        wake = table.get("wake") if isinstance(table, dict) else None
        if role not in roles.ROLES:
            print(
                f"Warning: [watch.roles.{role}] is ignored; roles are {', '.join(roles.ROLES)}",
                file=sys.stderr,
            )
        elif not isinstance(wake, list) or not all(k in roles.KINDS for k in wake):
            print(
                f"Warning: [watch.roles.{role}] wake must be a list of {', '.join(roles.KINDS)};"
                " keeping the default",
                file=sys.stderr,
            )
        else:
            found[role] = frozenset(wake)
    return found


def _debounce(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
        print("Warning: [watch] github_debounce must be seconds, 0 or more", file=sys.stderr)
        return WatchConfig.github_debounce

    return float(value)


def _reconcile(value: object) -> bool:
    if not isinstance(value, bool):
        print("Warning: [watch] reconcile must be true or false", file=sys.stderr)
        return WatchConfig.reconcile

    return value


def _doc_plugins(data: object) -> tuple[command.Plugin, ...]:
    if not isinstance(data, dict):
        print("Warning: [watch.doc] must be a table", file=sys.stderr)
        return plugin.defaults()

    return plugin.parse(data.get("plugins", list(plugin.DEFAULT_ENTRIES)))


def _no_wait_checks(found: object) -> tuple[re.Pattern[str], ...]:
    """Each entry is a regex over `<context>: <description>` of a failed or pending commit status."""
    if not isinstance(found, list) or not all(isinstance(g, str) for g in found):
        print("Warning: [watch.pr] no_wait_checks must be a list of patterns", file=sys.stderr)
        return ()

    patterns = []
    for entry in found:
        try:
            patterns.append(re.compile(entry))
        except (re.error, OverflowError) as e:
            print(
                f"Warning: [watch.pr] no_wait_checks entry {entry!r} is ignored: {e}",
                file=sys.stderr,
            )
    return tuple(patterns)


def parse(data: dict, tables: dict | None = None) -> WatchConfig:
    """*tables* is the whole config file, for each source's own table."""
    pr = data.get("pr", {})
    values: dict[str, bool] = {}
    for key in ("skip_outdated", "skip_resolved", "link_nudge"):
        default = getattr(PrConfig, key)
        value = pr.get(key, default)
        if not isinstance(value, bool):
            print(f"Warning: [watch.pr] {key} must be a boolean", file=sys.stderr)
            value = default
        values[key] = value
    trusted = pr.get("trusted_commenters", [])
    if not isinstance(trusted, list) or not all(isinstance(t, str) for t in trusted):
        print("Warning: [watch.pr] trusted_commenters must be a list of logins", file=sys.stderr)
        trusted = []
    for entry in (t for t in trusted if not _qualified(t)):
        print(
            f"Warning: [watch.pr] trusted_commenters entry {entry!r} is ignored; "
            "write it as host/login, such as github.com/alice",
            file=sys.stderr,
        )
    return WatchConfig(
        pr=PrConfig(
            **values,
            trusted_commenters=frozenset(q for t in trusted if (q := _qualified(t))),
            no_wait_checks=_no_wait_checks(pr.get("no_wait_checks", [])),
        ),
        roles=_roles(data.get("roles", {})),
        github_debounce=_debounce(data.get("github_debounce", WatchConfig.github_debounce)),
        reconcile=_reconcile(data.get("reconcile", WatchConfig.reconcile)),
        doc_plugins=_doc_plugins(data.get("doc", {})),
        sources=source_plugin.parse(
            data.get("sources", list(source_plugin.DEFAULT_ENTRIES)), tables or {}, OWN_KINDS
        ),
    )
