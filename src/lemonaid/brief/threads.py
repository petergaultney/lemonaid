"""A brief's threads: each started by its user, and answered in place by its lemon.

They are the reverse of `## Questions` (see `questions`), which holds what a lemon asks its user.
Lemonaid writes each one, numbered so that a message and a reply can name it. What each side says
stands under a `#### <who> (<when>)` heading, in Markdown. A `_Collapsed_` line above them says the
user has collapsed the thread, so every view of the brief shows it alike.
"""

import dataclasses
import datetime
import re
import textwrap
from collections import abc

from . import flags, invisible, layout, sections

HEADING = "Threads"
_QUESTION = re.compile(r"T(?P<number>\d+): (?P<question>.+)")
_SAID = re.compile(r"(?P<who>.+) \((?P<at>\d{4}-\d\d-\d\d \d\d:\d\d)\)")
_COLLAPSED = "_Collapsed_"
_TITLE_CHARS = 70
_COUNT = "Threads started"  # the header line that keeps a deleted thread's number from reuse
_ABOVE = ("questions", "now")  # the section goes under the first of these the brief has


@dataclasses.dataclass(frozen=True)
class Turn:
    who: str
    at: str
    text: str  # Markdown


@dataclasses.dataclass(frozen=True)
class Entry:
    number: int
    question: str  # its heading: what the first turn says, cut to one short line
    turns: tuple[Turn, ...]  # at least one, its user's
    collapsed: bool = False

    @property
    def waiting(self) -> bool:
        """Whether its user had the last word."""
        return self.turns[-1].who == self.turns[0].who


def _section(text: str) -> sections.Heading | None:
    return next((h for h in sections.scan(text) if h.level == 2 and h.name == HEADING), None)


def _headings(text: str) -> list[tuple[sections.Heading, int, str]]:
    section = _section(text)
    return [
        (h, int(match["number"]), match["question"])
        for h in sections.scan(text)
        if section
        and h.level == 3
        and section.start < h.start < section.end
        and (match := _QUESTION.fullmatch(h.name))
    ]


def _turns(text: str, thread: sections.Heading) -> tuple[Turn, ...]:
    return tuple(
        Turn(
            match["who"],
            match["at"],
            invisible.removed("\n".join(sections.body(text, h))).strip(),
        )
        for h in sections.scan(text)
        if h.level == 4
        and thread.start < h.start < thread.end
        and (match := _SAID.fullmatch(h.name))
    )


def _is_collapsed(text: str, thread: sections.Heading) -> bool:
    return _COLLAPSED in sections.body(text, thread, direct=True)[:1]


def entries(text: str) -> tuple[Entry, ...]:
    return tuple(
        Entry(number, question, turns, _is_collapsed(text, heading))
        for heading, number, question in _headings(text)
        if (turns := _turns(text, heading))
    )


def unanswered(text: str) -> tuple[Entry, ...]:
    return tuple(entry for entry in entries(text) if entry.waiting)


def _without_section(text: str) -> str:
    section = _section(text)
    if section is None:
        return text

    lines = text.splitlines()
    return "\n".join([*lines[: section.start], *lines[section.end :]]) + "\n"


def without(text: str) -> str:
    """*text* less the threads and their count, for readers of what it says about the work."""
    left = _without_section(text)
    return flags.with_value(left, _COUNT, "") if flags.number(left, _COUNT) else left


def _shown(said: str) -> str:
    """*said* with nothing in it hidden, as a comment or `<wbr>` would be."""
    return said.replace("<!--", "&lt;!--").replace("<wbr>", "&lt;wbr>")


def _title(said: str) -> str:
    """The start of *said* as a heading's text: one line, its last `#` kept."""
    line = " ".join(said.split())
    if len(line) > _TITLE_CHARS:
        whole_words = textwrap.shorten(line, _TITLE_CHARS, placeholder="...")
        line = whole_words if whole_words != "..." else f"{line[: _TITLE_CHARS - 3]}..."
    line = _shown(line)
    return f"{line} #" if line.endswith("#") else line


def _inserted(text: str, block: abc.Sequence[str]) -> str:
    source = text.splitlines()
    if section := _section(text):
        at = section.end
    else:
        block = [f"## {HEADING}", "", *block]
        found = {h.name.lower(): h.end for h in sections.scan(text) if h.level == 2}
        above = next((found[name] for name in _ABOVE if name in found), None)
        if above is None:
            return sections.insert(text, HEADING, block[2:])

        at = above
    before = source[:at]
    while before and not before[-1].strip():
        before.pop()
    return "\n".join([*before, "", *block, "", *source[at:]]).rstrip() + "\n"


def _left_open(markdown: str) -> str:
    """What *markdown* opens and never closes, which would take in whatever follows it, or ""."""
    if [h.name for h in sections.scan(f"\n{markdown}\n\n# end\n")][-1:] != ["end"]:
        return "code fence"

    end = "<!-- end -->\n"
    return "" if invisible.ending(f"{markdown}\n\n{end}")[1] == end else "HTML comment"


def _said(who: str, at: datetime.datetime, said: str) -> list[str]:
    """One turn's lines. A heading in *said* is in bold instead, since it would end the turn or
    share its name with one of the brief's own."""
    if not invisible.removed(said).strip():
        raise ValueError("There is nothing in it")

    if left := _left_open(said):
        raise ValueError(f"It opens a {left} it never closes; close it")

    lines = ["", *said.strip("\n").rstrip().splitlines()]  # so a first `---` is no frontmatter
    for heading in sections.scan("\n".join(lines)):
        lines[heading.start] = f"**{heading.name}**"
    return [f"#### {who} ({at:%Y-%m-%d %H:%M})", *lines]


def asked(text: str, question: str, who: str, at: datetime.datetime) -> tuple[str, int]:
    """*text* with a thread added last that *who* starts with *question*, and its number."""
    if not question.strip():
        raise ValueError("Type a question first")

    number = max([flags.number(text, _COUNT), *(n for _, n, _ in _headings(text))]) + 1
    block = [f"### T{number}: {_title(question)}", "", *_said(who, at, _shown(question))]
    after = flags.with_value(_inserted(text, block), _COUNT, str(number))
    if number not in {entry.number for entry in unanswered(after)}:
        raise ValueError("The brief can't hold that question as typed; reword it")

    return after, number


def _numbered(text: str, number: int, question: str = "") -> sections.Heading:
    """Thread *number*'s heading; with *question*, only if that is still its title, since a
    view may be drawn from the brief before it was edited by hand."""
    found = _headings(text)
    heading = next((h for h, n, q in found if n == number and question in ("", q)), None)
    if heading is None:
        have = ", ".join(f"T{n}" for _, n, _ in found) or "none"
        what = f"T{number}: {question}" if question else f"T{number}"
        raise ValueError(f"The brief has no {what}; its threads: {have}")

    if left := _left_open("\n".join(sections.body(text, heading))):
        raise ValueError(
            f"T{number} opens a {left} it never closes, so where it ends can't be told;"
            " close it in the brief first"
        )

    return heading


def replied(text: str, number: int, said: str, who: str, at: datetime.datetime) -> str:
    """*text* with *said* added last to thread *number*, which it opens."""
    heading = _numbered(text, number)
    body = sections.body(text, heading)
    kept = body[1:] if _is_collapsed(text, heading) else body
    return sections.replace(text, heading, [*layout.trimmed(kept), "", *_said(who, at, said)])


def folded(text: str, number: int, question: str, collapsed: bool) -> str:
    """*text* with thread *number* collapsed, or open."""
    heading = _numbered(text, number, question)
    body = sections.body(text, heading)
    kept = layout.trimmed(body[1:] if _is_collapsed(text, heading) else body)
    return sections.replace(text, heading, [*([_COLLAPSED, ""] if collapsed else []), *kept])


def deleted(text: str, number: int, question: str) -> str:
    """*text* less thread *number*, and less the section once it is empty."""
    left = sections.replace(text, _numbered(text, number, question), [], remove=True)
    section = _section(left)
    return _without_section(left) if section and not sections.body(left, section) else left


def dropped(before: str, after: str) -> list[str]:
    """Why an edit from *before* to *after* may not be made: it loses a question still unanswered."""
    left = {entry.number for entry in entries(after)}
    return [
        f"the edit removes T{entry.number}, which you haven't answered; run"
        f" `lemonaid brief reply --self {entry.number} -`"
        for entry in unanswered(before)
        if entry.number not in left
    ]
