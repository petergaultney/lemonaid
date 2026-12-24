"""Single header lines of a brief, such as `Hidden: yes`, which its frontmatter keeps as `true`."""

import re

from . import frontmatter, store

_ON = ("yes", "true")


def _line(label: str) -> re.Pattern[str]:
    return re.compile(rf"{re.escape(label)}:\s*(.*)", re.IGNORECASE)


def _values(text: str, label: str) -> list[str]:
    line = _line(label)
    lines = frontmatter.legacy(text).splitlines()
    return [
        found.group(1).strip()
        for each in lines[: store.header_end(lines)]
        if (found := line.fullmatch(each.strip()))
    ]


def is_on(text: str, label: str) -> bool:
    return any(value.lower() in _ON for value in _values(text, label))


def number(text: str, label: str) -> int:
    return max((int(value) for value in _values(text, label) if value.isdecimal()), default=0)


def with_flag(text: str, label: str, on: bool) -> str:
    return with_value(text, label, "yes" if on else "")


def with_value(text: str, label: str, value: str) -> str:
    """*text* with the header's *label* line set to *value*, or removed for ""."""
    line = _line(label)
    lines = text.splitlines()
    end = store.header_end(lines)
    kept = []
    for i, each in enumerate(lines):
        if i < end and line.fullmatch(each.strip()):
            continue

        if i < end and i and not each.strip() and line.fullmatch(lines[i - 1].strip()):
            continue

        kept.append(each)

    if not value:
        return "\n".join(kept).rstrip("\n") + "\n"

    at = 1 if kept and kept[0].startswith("# ") else 0
    return (
        "\n".join([*kept[:at], "", f"{label}: {value}", *kept[at:]]).lstrip("\n").rstrip("\n")
        + "\n"
    )
