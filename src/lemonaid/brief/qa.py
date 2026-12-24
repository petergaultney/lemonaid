"""A brief's questions from its user, each answered in place by its lemon.

They are the reverse of `## Questions` (see `questions`), which holds what a lemon asks its user.
Lemonaid writes each question, numbered so that a message and an answer can name it; whatever
stands under its `*Asked ...*` line is the answer, in Markdown. That line also says when the user
has collapsed the answer, so every view of the brief shows it alike.
"""

import dataclasses
import datetime
import re
from collections import abc

from . import flags, invisible, sections

HEADING = "Q&A"
_QUESTION = re.compile(r"Q(?P<number>\d+): (?P<question>.+)")
_ASKED = re.compile(r"\*Asked (?P<asked>[^*,]+)(?P<collapsed>, collapsed)?\*\s*")
_COUNT = "Questions asked"  # the header line that keeps a deleted question's number from reuse
_ABOVE = ("questions", "now")  # the section goes under the first of these the brief has


@dataclasses.dataclass(frozen=True)
class Entry:
    number: int
    question: str
    asked: str  # when, as the brief says it
    answer: str  # Markdown; "" until the lemon answers
    collapsed: bool = False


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


def _entry(text: str, heading: sections.Heading, number: int, question: str) -> Entry:
    lines = sections.body(text, heading)
    asked = _ASKED.fullmatch(lines[0]) if lines else None
    answer = invisible.removed("\n".join(lines[1:] if asked else lines)).strip()
    return Entry(
        number,
        question,
        asked["asked"] if asked else "",
        answer,
        bool(asked and asked["collapsed"] and answer),
    )


def entries(text: str) -> tuple[Entry, ...]:
    return tuple(_entry(text, *found) for found in _headings(text))


def unanswered(text: str) -> tuple[Entry, ...]:
    return tuple(entry for entry in entries(text) if not entry.answer)


def _without_section(text: str) -> str:
    section = _section(text)
    if section is None:
        return text

    lines = text.splitlines()
    return "\n".join([*lines[: section.start], *lines[section.end :]]) + "\n"


def without(text: str) -> str:
    """*text* less the questions and their count, for readers of what it says about the work."""
    left = _without_section(text)
    return flags.with_value(left, _COUNT, "") if flags.number(left, _COUNT) else left


def _one_line(question: str) -> str:
    """*question* as a heading's text: one line, with nothing in it hidden, its last `#` kept."""
    line = " ".join(question.split()).replace("<!--", "&lt;!--").replace("<wbr>", "&lt;wbr>")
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


def asked(text: str, question: str, at: datetime.datetime) -> tuple[str, int]:
    """*text* with *question* added last, and its number."""
    line = _one_line(question)
    if not line:
        raise ValueError("Type a question first")

    number = max([flags.number(text, _COUNT), *(n for _, n, _ in _headings(text))]) + 1
    block = [f"### Q{number}: {line}", "", f"*Asked {at:%Y-%m-%d %H:%M}*"]
    after = flags.with_value(_inserted(text, block), _COUNT, str(number))
    if number not in {entry.number for entry in unanswered(after)}:
        raise ValueError("The brief can't hold that question as typed; reword it")

    return after, number


def _left_open(markdown: str) -> str:
    """What *markdown* opens and never closes, which would take in whatever follows it, or ""."""
    if [h.name for h in sections.scan(f"\n{markdown}\n\n# end\n")][-1:] != ["end"]:
        return "code fence"

    end = "<!-- end -->\n"
    return "" if invisible.ending(f"{markdown}\n\n{end}")[1] == end else "HTML comment"


def _without_headings(answer: str) -> list[str]:
    """*answer*'s lines with each heading in bold instead, since a heading would end the answer
    or share its name with one of the brief's own."""
    lines = ["", *answer.strip("\n").rstrip().splitlines()]  # so a first `---` is no frontmatter
    for heading in sections.scan("\n".join(lines)):
        lines[heading.start] = f"**{heading.name}**"
    return lines[1:]


def _numbered(text: str, number: int, question: str = "") -> sections.Heading:
    """Question *number*'s heading; with *question*, only if that is what it still asks, since a
    view may be drawn from the brief before it was edited by hand."""
    found = _headings(text)
    heading = next((h for h, n, q in found if n == number and question in ("", q)), None)
    if heading is None:
        have = ", ".join(f"Q{n}" for _, n, _ in found) or "none"
        what = f"Q{number}: {question}" if question else f"Q{number}"
        raise ValueError(f"The brief has no {what}; its questions: {have}")

    if left := _left_open("\n".join(sections.body(text, heading))):
        raise ValueError(
            f"Q{number}'s answer opens a {left} it never closes, so where it ends can't be told;"
            " close it in the brief first"
        )

    return heading


def _asked_line(text: str, heading: sections.Heading, collapsed: bool) -> list[str]:
    lines = sections.body(text, heading)
    asked = _ASKED.fullmatch(lines[0]) if lines else None
    return [f"*Asked {asked['asked']}{', collapsed' if collapsed else ''}*"] if asked else []


def answered(text: str, number: int, answer: str) -> str:
    """*text* with *answer* under question *number*, open, in place of any answer it had."""
    heading = _numbered(text, number)
    if not invisible.removed(answer).strip():
        raise ValueError("The answer is empty")

    if left := _left_open(answer):
        raise ValueError(f"The answer opens a {left} it never closes; close it")

    asked = _asked_line(text, heading, collapsed=False)
    return sections.replace(
        text, heading, [*asked, *([""] if asked else []), *_without_headings(answer)]
    )


def folded(text: str, number: int, question: str, collapsed: bool) -> str:
    """*text* with question *number*'s answer collapsed, or open."""
    heading = _numbered(text, number, question)
    body = sections.body(text, heading)
    asked = _asked_line(text, heading, collapsed)
    if not asked:
        raise ValueError(f"Q{number} has no `*Asked ...*` line to say it is collapsed on")

    return sections.replace(text, heading, [*asked, *body[1:]])


def deleted(text: str, number: int, question: str) -> str:
    """*text* less question *number* and its answer, and less the section once it is empty."""
    left = sections.replace(text, _numbered(text, number, question), [], remove=True)
    section = _section(left)
    return _without_section(left) if section and not sections.body(left, section) else left


def dropped(before: str, after: str) -> list[str]:
    """Why an edit from *before* to *after* may not be made: it loses a question still unanswered."""
    left = {entry.number for entry in entries(after)}
    return [
        f"the edit removes Q{entry.number}, which you haven't answered; run"
        f" `lemonaid brief answer --self {entry.number} -`"
        for entry in unanswered(before)
        if entry.number not in left
    ]
