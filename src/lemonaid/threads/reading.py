"""A brief's threads, each started by its user or by its lemon, who take turns in it.

Lemonaid writes each one, numbered so that a message and a reply can name it. What each side says
stands under a `#### <who> (<when>)` heading, in Markdown. The lemon's turns are the ones under its
own name, the name half of the brief's Brief-ID, or under `lemon` in a brief without one. A name it
had before counts too, which the brief's `contributors` record.

Lines above the turns say how the thread stands, so every view of the brief shows it alike:
`_Collapsed_` once its user collapses it, and `_Settled (<when>)_`, with the reason if the lemon gave
one, once the lemon has nothing more to say in it. Whoever speaks next removes both.
"""

import re

from ..brief import flags, frontmatter, identity, invisible, sections
from . import record

HEADING = "Threads"
_TITLED = re.compile(r"T(?P<number>\d+): (?P<title>.+)")
SAID = re.compile(r"(?P<who>.+) \((?P<at>\d{4}-\d\d-\d\d \d\d:\d\d)\)")
COLLAPSED = "_Collapsed_"
_SETTLED = re.compile(r"_Settled \((?P<at>[^)]+)\)(?:: (?P<reason>.+))?_")
_LEMON = "lemon"  # who speaks for a brief that has no name
COUNT = "Threads started"  # the header line that keeps a deleted thread's number from reuse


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


def section_of(text: str) -> sections.Heading | None:
    return next((h for h in sections.scan(text) if h.level == 2 and h.name == HEADING), None)


def headings(text: str) -> list[tuple[sections.Heading, int, str]]:
    section = section_of(text)
    return [
        (h, int(match["number"]), match["title"])
        for h in sections.scan(text)
        if section
        and h.level == 3
        and section.start < h.start < section.end
        and (match := _TITLED.fullmatch(h.name))
    ]


def _turns(text: str, thread: sections.Heading) -> tuple[record.Turn, ...]:
    lemons = _lemon_names(text)
    return tuple(
        record.Turn(
            match["who"],
            match["at"],
            invisible.removed("\n".join(sections.body(text, h))).strip(),
            match["who"] in lemons,
        )
        for h in sections.scan(text)
        if h.level == 4
        and thread.start < h.start < thread.end
        and (match := SAID.fullmatch(h.name))
    )


def state(text: str, thread: sections.Heading) -> tuple[bool, record.Settled | None]:
    """Whether the thread is collapsed, and how it was settled."""
    lines = sections.body(text, thread, direct=True)
    settled = next((match for line in lines if (match := _SETTLED.fullmatch(line))), None)
    return COLLAPSED in lines, settled and record.Settled(settled["at"], settled["reason"] or "")


def entries(text: str) -> tuple[record.Entry, ...]:
    return tuple(
        record.Entry(number, title, turns, *state(text, heading))
        for heading, number, title in headings(text)
        if (turns := _turns(text, heading))
    )


def unanswered(text: str) -> tuple[record.Entry, ...]:
    return tuple(entry for entry in entries(text) if entry.waiting)


def without_section(text: str) -> str:
    section = section_of(text)
    if section is None:
        return text

    lines = text.splitlines()
    return "\n".join([*lines[: section.start], *lines[section.end :]]) + "\n"


def without(text: str) -> str:
    """*text* less the threads and their count, for readers of what it says about the work."""
    left = without_section(text)
    return flags.with_value(left, COUNT, "") if flags.number(left, COUNT) else left


def left_open(markdown: str) -> str:
    """What *markdown* opens and never closes, which would take in whatever follows it, or ""."""
    if [h.name for h in sections.scan(f"\n{markdown}\n\n# end\n")][-1:] != ["end"]:
        return "code fence"

    end = "<!-- end -->\n"
    return "" if invisible.ending(f"{markdown}\n\n{end}")[1] == end else "HTML comment"


def numbered(text: str, number: int, title: str = "") -> sections.Heading:
    """Thread *number*'s heading; with *title*, only if it still has that one, since a
    view may be drawn from the brief before it was edited by hand."""
    found = headings(text)
    heading = next((h for h, n, t in found if n == number and title in ("", t)), None)
    if heading is None:
        have = ", ".join(f"T{n}" for _, n, _ in found) or "none"
        what = f"T{number}: {title}" if title else f"T{number}"
        raise ValueError(f"The brief has no {what}; its threads: {have}")

    if left := left_open("\n".join(sections.body(text, heading))):
        raise ValueError(
            f"T{number} opens a {left} it never closes, so where it ends can't be told;"
            " close it in the brief first"
        )

    return heading


def found(text: str, number: int, title: str) -> record.Entry:
    """Thread *number*, only if that is still its title."""
    numbered(text, number, title)
    return next(entry for entry in entries(text) if entry.number == number)
