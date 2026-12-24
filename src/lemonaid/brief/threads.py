"""A brief's threads, each started by its user or by its lemon, who take turns in it.

Lemonaid writes each one, numbered so that a message and a reply can name it. What each side says
stands under a `#### <who> (<when>)` heading, in Markdown. The lemon's turns are the ones under its
own name, the name half of the brief's Brief-ID, or under `lemon` in a brief without one. A name it
had before counts too, which the brief's `contributors` record.

Lines above the turns say how the thread stands, so every view of the brief shows it alike:
`_Collapsed_` once its user collapses it, and `_Settled (<when>)_`, with the reason if the lemon gave
one, once the lemon has nothing more to say in it. Whoever speaks next removes both.
"""

import dataclasses
import datetime
import itertools
import re
import textwrap
from collections import abc

from . import flags, frontmatter, identity, invisible, layout, sections

HEADING = "Threads"
_QUESTION = re.compile(r"T(?P<number>\d+): (?P<question>.+)")
_SAID = re.compile(r"(?P<who>.+) \((?P<at>\d{4}-\d\d-\d\d \d\d:\d\d)\)")
_COLLAPSED = "_Collapsed_"
_SETTLED = re.compile(r"_Settled \((?P<at>[^)]+)\)(?:: (?P<reason>.+))?_")
_LABELLED = re.compile(r"^(?:#{3}|\s*[-*+])\s+[*_]*T(\d+)\b", re.MULTILINE)  # a question of its own
_LEMON = "lemon"  # who speaks for a brief that has no name
_TITLE_CHARS = 70
_COUNT = "Threads started"  # the header line that keeps a deleted thread's number from reuse
_ABOVE = ("questions", "now")  # the section goes under the first of these the brief has


@dataclasses.dataclass(frozen=True)
class Turn:
    who: str
    at: str
    text: str  # Markdown
    lemon: bool  # the brief's own lemon says it, not its user


@dataclasses.dataclass(frozen=True)
class Settled:
    at: str
    reason: str = ""


@dataclasses.dataclass(frozen=True)
class Entry:
    number: int
    question: str  # its heading: what the first turn says, cut to one short line
    turns: tuple[Turn, ...]  # at least one
    collapsed: bool = False
    settled: Settled | None = None

    @property
    def waiting(self) -> bool:
        """Whether the lemon owes a reply: its user had the last word."""
        return not self.settled and not self.turns[-1].lemon

    @property
    def asks(self) -> bool:
        """Whether the lemon started it and waits for its user."""
        return not self.settled and self.turns[0].lemon and self.turns[-1].lemon


def label(number: int) -> str:
    return f"T{number}"


def need(entry: Entry) -> str:
    """The Needs bullet that points to a thread the lemon started."""
    return f"{label(entry.number)}: {entry.question}"


def asking(asked: abc.Iterable[Entry], bullet: str) -> Entry | None:
    """The thread whose lemon waits for its user, that the Needs bullet *bullet* points to."""
    lead = bullet.split("\n", 1)[0].strip()
    return next((entry for entry in asked if entry.asks and need(entry) == lead), None)


def lemon_name(text: str) -> str:
    """Who the lemon of the brief *text* speaks as in its threads."""
    try:
        return identity.brief_name(identity.read(text)) or _LEMON
    except ValueError:
        return _LEMON  # `lemonaid brief check` reports a broken Brief-ID line


def _lemon_names(text: str) -> set[str]:
    values = frontmatter.readable(frontmatter.split(text)[0] or [])
    people = values.get("responsible-parties") or []
    earlier = {str(name) for name in frontmatter.contributors(values)} - {str(p) for p in people}
    return {_LEMON, lemon_name(text), *earlier}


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
    lemons = _lemon_names(text)
    return tuple(
        Turn(
            match["who"],
            match["at"],
            invisible.removed("\n".join(sections.body(text, h))).strip(),
            match["who"] in lemons,
        )
        for h in sections.scan(text)
        if h.level == 4
        and thread.start < h.start < thread.end
        and (match := _SAID.fullmatch(h.name))
    )


def _state(text: str, thread: sections.Heading) -> tuple[bool, Settled | None]:
    """Whether the thread is collapsed, and how it was settled."""
    lines = sections.body(text, thread, direct=True)
    settled = next((match for line in lines if (match := _SETTLED.fullmatch(line))), None)
    return _COLLAPSED in lines, settled and Settled(settled["at"], settled["reason"] or "")


def entries(text: str) -> tuple[Entry, ...]:
    return tuple(
        Entry(number, question, turns, *_state(text, heading))
        for heading, number, question in _headings(text)
        if (turns := _turns(text, heading))
    )


def renamed(text: str, new: str) -> str:
    """*text* with its lemon's turns under the name *new*, for when the lemon takes that name."""
    old, lines = lemon_name(text), text.splitlines(keepends=True)
    for thread, _, _ in _headings(text):
        for turn in sections.scan(text):
            said = _SAID.fullmatch(turn.name) if turn.level == 4 else None
            if said and said["who"] == old and thread.start < turn.start < thread.end:
                lines[turn.start] = lines[turn.start].replace(old, new, 1)

    return "".join(lines)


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


def started(text: str, said: str, who: str, at: datetime.datetime) -> tuple[str, int]:
    """*text* with a thread added last that *who* starts with *said*, and its number."""
    if not said.strip():
        raise ValueError("Type something first")

    used = max([flags.number(text, _COUNT), *(n for _, n, _ in _headings(text))])
    others = {int(n) for n in _LABELLED.findall(without(text))}
    number = next(n for n in itertools.count(used + 1) if n not in others)
    block = [f"### {label(number)}: {_title(said)}", "", *_said(who, at, said)]
    after = flags.with_value(_inserted(text, block), _COUNT, str(number))
    if number not in {entry.number for entry in entries(after)}:
        raise ValueError("The brief can't hold that as typed; reword it")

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


def note(entry: Entry) -> str:
    """How *entry* stands, for a view to say under its turns, or ""."""
    if entry.settled:
        why = f": {entry.settled.reason}" if entry.settled.reason else ""
        return f"Settled {entry.settled.at}{why}"

    return "No answer yet" if entry.waiting else "Waiting for you" if entry.asks else ""


def found(text: str, number: int, question: str) -> Entry:
    """Thread *number*, only if *question* is still its title."""
    _numbered(text, number, question)
    return next(entry for entry in entries(text) if entry.number == number)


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
    return _with_state(text, _numbered(text, number), (), _said(who, at, said))


def _settled_line(settled: Settled | None) -> list[str]:
    if settled is None:
        return []

    return [f"_Settled ({settled.at}){f': {settled.reason}' if settled.reason else ''}_"]


def folded(text: str, number: int, question: str, collapsed: bool) -> str:
    """*text* with thread *number* collapsed, or open."""
    heading = _numbered(text, number, question)
    _, settled = _state(text, heading)
    return _with_state(
        text, heading, [*([_COLLAPSED] if collapsed else []), *_settled_line(settled)]
    )


def settled(text: str, number: int, reason: str, at: datetime.datetime) -> str:
    """*text* with thread *number* collapsed and needing nothing more from its lemon."""
    line = " ".join(shown(reason).split())
    how = Settled(f"{at:%Y-%m-%d %H:%M}", line)
    return _with_state(text, _numbered(text, number), [_COLLAPSED, *_settled_line(how)])


def deleted(text: str, number: int, question: str) -> str:
    """*text* less thread *number*, and less the section once it is empty."""
    left = sections.replace(text, _numbered(text, number, question), [], remove=True)
    section = _section(left)
    return _without_section(left) if section and not sections.body(left, section) else left


def dropped(before: str, after: str) -> list[str]:
    """Why an edit from *before* to *after* may not be made: it loses a thread that waits for the lemon."""
    left = {entry.number for entry in entries(after)}
    return [
        f"the edit removes T{entry.number}, which waits for you; run"
        f" `lemonaid brief reply --self {entry.number} -`, or `lemonaid brief settle`"
        for entry in unanswered(before)
        if entry.number not in left
    ]
