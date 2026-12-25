"""Each change to a brief's threads, as the brief's new text."""

import datetime
import itertools
import re
import textwrap
from collections import abc

from ..brief import flags, invisible, layout, sections
from . import reading, record

_LABELLED = re.compile(r"^(?:#{3}|\s*[-*+])\s+[*_]*T(\d+)\b", re.MULTILINE)  # a question of its own
_TITLE_CHARS = 70
_ABOVE = ("questions", "now")  # the section goes under the first of these the brief has


def renamed(text: str, new: str) -> str:
    """*text* with its lemon's turns under the name *new*, for when the lemon takes that name."""
    old, lines = reading.lemon_name(text), text.splitlines(keepends=True)
    for thread, _, _ in reading.headings(text):
        for turn in sections.scan(text):
            said = reading.SAID.fullmatch(turn.name) if turn.level == 4 else None
            if said and said["who"] == old and thread.start < turn.start < thread.end:
                lines[turn.start] = lines[turn.start].replace(old, new, 1)

    return "".join(lines)


def shown(said: str) -> str:
    """*said* with nothing in it hidden, as a comment or `<wbr>` would be."""
    return said.replace("<!--", "&lt;!--").replace("<wbr>", "&lt;wbr>")


def _title(said: str) -> str:
    """The start of *said* as a heading's text: one line of its first paragraph, its last `#` kept."""
    line = " ".join(re.split(r"\n\s*\n", said.strip())[0].split())
    if len(line) > _TITLE_CHARS:
        whole_words = textwrap.shorten(line, _TITLE_CHARS, placeholder="...")
        line = whole_words if whole_words != "..." else f"{line[: _TITLE_CHARS - 3]}..."
    line = shown(line)
    return f"{line} #" if line.endswith("#") else line


def _inserted(text: str, block: abc.Sequence[str]) -> str:
    source = text.splitlines()
    if section := reading.section_of(text):
        at = section.end
    else:
        block = [f"## {reading.HEADING}", "", *block]
        ends = {h.name.lower(): h.end for h in sections.scan(text) if h.level == 2}
        above = next((ends[name] for name in _ABOVE if name in ends), None)
        if above is None:
            return sections.insert(text, reading.HEADING, block[2:])

        at = above
    before = source[:at]
    while before and not before[-1].strip():
        before.pop()
    return "\n".join([*before, "", *block, "", *source[at:]]).rstrip() + "\n"


def _said(who: str, at: datetime.datetime, said: str) -> list[str]:
    """One turn's lines. A heading in *said* is in bold instead, since it would end the turn or
    share its name with one of the brief's own."""
    if not invisible.removed(said).strip():
        raise ValueError("There is nothing in it")

    if left := reading.left_open(said):
        raise ValueError(f"It opens a {left} it never closes; close it")

    lines = ["", *said.strip("\n").rstrip().splitlines()]  # so a first `---` is no frontmatter
    for heading in sections.scan("\n".join(lines)):
        lines[heading.start] = f"**{heading.name}**"
    return [f"#### {who} ({at:%Y-%m-%d %H:%M})", *lines]


def started(text: str, said: str, who: str, at: datetime.datetime) -> tuple[str, int]:
    """*text* with a thread added last that *who* starts with *said*, and its number."""
    if not said.strip():
        raise ValueError("Type something first")

    used = max([flags.number(text, reading.COUNT), *(n for _, n, _ in reading.headings(text))])
    others = {int(n) for n in _LABELLED.findall(reading.without(text))}
    number = next(n for n in itertools.count(used + 1) if n not in others)
    block = [f"### {record.label(number)}: {_title(said)}", "", *_said(who, at, said)]
    after = flags.with_value(_inserted(text, block), reading.COUNT, str(number))
    if number not in {entry.number for entry in reading.entries(after)}:
        raise ValueError("The brief can't hold that as typed; reword it")

    return after, number


def _with_state(
    text: str, heading: sections.Heading, state: abc.Sequence[str], added: abc.Sequence[str] = ()
) -> str:
    """The thread with only *state*'s lines above its turns, and *added* below them."""
    lines = sections.body(text, heading)
    turns = lines[len(sections.body(text, heading, direct=True)) :]
    parts = [*([line] for line in state), layout.trimmed(turns), added]
    body = [line for part in parts if part for line in ("", *part)]
    return sections.replace(text, heading, body[1:])


def replied(text: str, number: int, said: str, who: str, at: datetime.datetime) -> str:
    """*text* with *said* added last to thread *number*, which it opens."""
    return _with_state(text, reading.numbered(text, number), (), _said(who, at, said))


def _settled_line(settled: record.Settled | None) -> list[str]:
    if settled is None:
        return []

    return [f"_Settled ({settled.at}){f': {settled.reason}' if settled.reason else ''}_"]


def folded(text: str, number: int, title: str, collapsed: bool) -> str:
    """*text* with thread *number* collapsed, or open."""
    heading = reading.numbered(text, number, title)
    _, settled = reading.state(text, heading)
    return _with_state(
        text, heading, [*([reading.COLLAPSED] if collapsed else []), *_settled_line(settled)]
    )


def settled(text: str, number: int, reason: str, at: datetime.datetime) -> str:
    """*text* with thread *number* collapsed and needing nothing more from its lemon."""
    line = " ".join(shown(reason).split())
    how = record.Settled(f"{at:%Y-%m-%d %H:%M}", line)
    return _with_state(
        text, reading.numbered(text, number), [reading.COLLAPSED, *_settled_line(how)]
    )


def deleted(text: str, number: int, title: str) -> str:
    """*text* less thread *number*, and less the section once it is empty."""
    left = sections.replace(text, reading.numbered(text, number, title), [], remove=True)
    section = reading.section_of(left)
    return reading.without_section(left) if section and not sections.body(left, section) else left


def dropped(before: str, after: str) -> list[str]:
    """Why an edit from *before* to *after* may not be made: it loses a thread that waits for the lemon."""
    left = {entry.number for entry in reading.entries(after)}
    return [
        f"the edit removes T{entry.number}, which waits for you; run"
        f" `lemonaid brief reply --self {entry.number} -`, or `lemonaid brief settle`"
        for entry in reading.unanswered(before)
        if entry.number not in left
    ]
