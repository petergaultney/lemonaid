"""The labelled parts of a brief's `## Now` section.

A worker writes each part either as a sub-heading (`### Needs you`) with
anything under it, or as a top-level bullet (`- Needs you: ...`) with its
own indented sub-bullets. Lines under no known label are kept, in order.

The request for a person is `Needs` followed by at most one word naming them
(`Needs`, `Needs you`, `Needs Alex`), kept as written.
"""

import dataclasses
import re
import textwrap
from collections import abc

from rich.cells import cell_len, set_cell_size

from . import invisible

_LABELS = {
    "running": "running",
    "waiting on": "waiting_on",
    "next": "next",
    "done": "done",
}
_HEADING = re.compile(r"#{3,6}\s+(?P<label>.+?)\s*:?\s*#*\s*")
_LABELLED_BULLET = re.compile(r"[-*+]\s+(?P<label>[^:]+?)\s*:\s*(?P<rest>.*)")
_NEEDS = re.compile(r"needs(?:\s+\S+)?", re.IGNORECASE)
_TOP_LEVEL_BULLET = re.compile(r"[-*+]\s")
_EMPTY = {"", "nothing", "none", "n/a", "-"}


@dataclasses.dataclass(frozen=True)
class Now:
    needs: str = ""
    needs_label: str = "Needs"
    running: str = ""
    waiting_on: str = ""
    next: str = ""
    done: str = ""
    other: str = ""


def _field(label: str) -> str:
    plain = label.strip().strip("*_").strip()
    return "needs" if _NEEDS.fullmatch(plain) else _LABELS.get(plain.lower(), "")


def _cleaned(lines: abc.Sequence[str]) -> str:
    """A part's Markdown, or "" when it only says there is nothing."""
    first, *rest = lines or [""]
    text = "\n".join([first.strip(), textwrap.dedent("\n".join(rest))]).strip()
    return "" if text.rstrip(".").strip().lower() in _EMPTY else text


def parse(now: str) -> Now:
    parts: dict[str, list[str]] = {field: [] for field in ("needs", *_LABELS.values(), "other")}
    needs_label = "Needs"
    current = "other"
    from_bullet = False
    for line in now.splitlines():
        if heading := _HEADING.fullmatch(invisible.removed(line)):
            current = _field(heading["label"]) or "other"
            from_bullet = False
            if current == "needs":
                needs_label = heading["label"].strip("*_").strip()
            if current == "other":
                parts["other"].append(line)
            continue

        bullet = _LABELLED_BULLET.fullmatch(line)
        if bullet and (field := _field(bullet["label"])):
            current, from_bullet = field, True
            parts[field].append(bullet["rest"])
            if field == "needs":
                needs_label = bullet["label"].strip("*_").strip()
            continue

        if from_bullet and _TOP_LEVEL_BULLET.match(line):
            current, from_bullet = "other", False

        parts[current].append(line)

    cleaned = {field: _cleaned(lines) for field, lines in parts.items()}
    return Now(needs_label=needs_label if cleaned["needs"] else "Needs", **cleaned)


_LINK = re.compile(r"\[(?P<text>[^\]]*)\]\((?:[^()]|\([^()]*\))*\)")
_OPAQUE = re.compile(rf"{_LINK.pattern}|\b\w+://\S*")
_URL = re.compile(r"\b\w+://\S*")
_MAX_NAME_WORDS = 4


def outside_party(waiting_on: str) -> str:
    """Who an `outside` brief waits on: the short label before the first colon outside any link
    or URL in the first `### Waiting on` line (`Caleb: changes on #674`), or "" when it names no
    one. A run of prose of more than a few words is not a name."""
    first = next((line for line in waiting_on.splitlines() if line.strip()), "")
    line = re.sub(r"^\s*[-*+]\s+", "", first)
    masked = _OPAQUE.sub(lambda m: "\0" * len(m[0]), line)
    colon = masked.find(":")
    if colon < 0:
        return ""

    name = _URL.sub("", _LINK.sub(r"\g<text>", line[:colon])).strip().strip("*_").strip()
    return name if len(name.split()) <= _MAX_NAME_WORDS else ""


def short_party(party: str, room: int) -> str:
    """*party* when it fits in *room* terminal cells, else its first word, cut with an ellipsis to fit."""
    if cell_len(party) <= room:
        return party

    first = party.split()[0]
    return first if cell_len(first) <= room else set_cell_size(first, room - 3).rstrip() + "..."


def is_list(text: str) -> bool:
    return bool(_TOP_LEVEL_BULLET.match(text))


def summary(text: str) -> str:
    """One line for a part: its lead line, or its first item and how many more there are."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return ""

    if not _TOP_LEVEL_BULLET.match(lines[0]):
        return lines[0].strip()

    items = [line[2:].strip() for line in lines if _TOP_LEVEL_BULLET.match(line)]
    return items[0] if len(items) == 1 else f"{items[0]} (+{len(items) - 1} more)"
