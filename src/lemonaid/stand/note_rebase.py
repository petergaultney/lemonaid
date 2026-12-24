"""Where a passage a person selected in a vault note is, once the note has changed under them.

A diff picks one way to line two texts up, and when a copy of some words was deleted there can be
several as good, each keeping a different copy. So a passage is followed only when every best
alignment (longest common subsequence) puts it in the same place and puts no other copy there, or
when its line is the only one like it in both.
"""

import re
import typing as ty
from collections import abc

CHANGED = "that passage has changed in the note since you selected it: read the note again"
_MOST_COMPARED: ty.Final = 25_000_000  # pairs of lines or words, a few seconds' work


def _common(old: abc.Sequence[str], new: abc.Sequence[str]) -> list[int]:
    """The length of the longest common subsequence of *old* and each prefix of *new*."""
    row = [0] * (len(new) + 1)
    for each in old:
        diagonal = 0
        for j, other in enumerate(new, 1):
            above = row[j]
            row[j] = diagonal + 1 if each == other else max(above, row[j - 1])
            diagonal = above
    return row


def _partners(old: abc.Sequence[str], new: abc.Sequence[str], at: int) -> list[int]:
    """Each place in *new* that some best alignment gives `old[at]`; none when one leaves it out."""
    before = _common(old[:at], new)
    after = _common(old[:at:-1], new[::-1])[::-1]  # after[j] is for new[j:]
    without = max(b + a for b, a in zip(before, after, strict=True))
    paired = {j: before[j] + 1 + after[j + 1] for j, each in enumerate(new) if each == old[at]}
    best = max(paired.values(), default=0)
    return [j for j, length in paired.items() if length == best > without]


def _partner(old: abc.Sequence[str], new: abc.Sequence[str], at: int) -> int | None:
    """The one place in *new* for `old[at]`, when nothing else in *old* could be there."""
    found = _partners(old, new, at)
    return found[0] if len(found) == 1 and _partners(new, old, found[0]) == [at] else None


def _line_partner(old: abc.Sequence[str], new: abc.Sequence[str], at: int) -> int | None:
    """`_partner`, or wherever a line found once in each has moved to."""
    if old[at].strip() and old.count(old[at]) == new.count(old[at]) == 1:
        return new.index(old[at])

    return _partner(old, new, at)


class _Piece(ty.NamedTuple):
    start: int
    text: str


def _pieces(pattern: str, text: str) -> list[_Piece]:
    return [_Piece(m.start(), m.group()) for m in re.finditer(pattern, text)]


def _carried(
    old: abc.Sequence[_Piece],
    new: abc.Sequence[_Piece],
    start: int,
    end: int,
    partner: abc.Callable[[abc.Sequence[str], abc.Sequence[str], int], int | None],
) -> tuple[int, int] | None:
    """The span *start* to *end* of the text of *old* in the text of *new*, when the pieces at its
    ends are both there still."""
    if len(old) * len(new) > _MOST_COMPARED:
        return None

    within = [i for i, p in enumerate(old) if p.start < end and start < p.start + len(p.text)]
    if not within:
        return None

    was, now = [p.text for p in old], [p.text for p in new]
    first, last = (partner(was, now, i) for i in (within[0], within[-1]))
    if first is None or last is None:
        return None

    return (
        new[first].start + start - old[within[0]].start,
        new[last].start + end - old[within[-1]].start,
    )


def _changed_run(
    old: list[_Piece], new: list[_Piece], start: int, end: int
) -> tuple[list[_Piece], list[_Piece]]:
    """The lines of *old* around the span, out to the nearest on each side that are certainly still
    in *new*, and the lines of *new* between those."""
    if len(old) * len(new) > _MOST_COMPARED:
        return [], []

    was, now = [p.text for p in old], [p.text for p in new]
    # only a line found once in each is a landmark: it needs no alignment to be told apart
    landmarks = {
        i: now.index(line)
        for i, line in enumerate(was)
        if line.strip() and was.count(line) == now.count(line) == 1
    }
    first = max((i for i in landmarks if old[i].start + len(old[i].text) <= start), default=-1)
    last = min((i for i in landmarks if old[i].start >= end), default=len(old))
    new_first, new_last = landmarks.get(first, -1), landmarks.get(last, len(new))
    return old[first + 1 : last], new[new_first + 1 : new_last]


def moved(old: str, new: str, start: int, end: int) -> tuple[int, int] | None:
    """Where the passage `old[start:end]` is in *new*, or None when it is gone or can't be told
    from another copy: in its own line, wherever that is now, or in what its line became."""
    if old == new:
        return start, end

    lines = _pieces(r"[^\r\n]+", old), _pieces(r"[^\r\n]+", new)
    found = _carried(*lines, start, end, _line_partner)
    if found is None:
        words = (
            [
                _Piece(line.start + word.start, word.text)
                for line in run
                for word in _pieces(r"\w+|[^\w\s]", line.text)
            ]
            for run in _changed_run(*lines, start, end)
        )
        found = _carried(*words, start, end, _partner)
    if found is None or new[slice(*found)].split() != old[start:end].split():
        return None

    return found
