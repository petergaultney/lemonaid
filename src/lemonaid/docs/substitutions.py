"""The commands a shell line runs inside `$(...)` and backticks.

Single quotes, comments, escapes and the bodies of quoted heredocs run nothing, so what
looks like a substitution there is text. An unquoted heredoc's body does run its
substitutions, and quotes in it are plain characters.

Each character is given once, in the innermost command it belongs to, so the work and
the output grow with the length of the text however deeply it nests.
"""

import bisect
import re
import typing as ty
from collections import abc, defaultdict, deque
from dataclasses import dataclass, field

_HEREDOC = re.compile(
    r"""<<(-?)[ \t]*((?:\\.|'[^']*'|"(?:\\.|[^"\\])*"|[^\s;&|<>()'"\\`])+)""", re.DOTALL
)
_QUOTING = re.compile(r"""\\(.)|'([^']*)'|"((?:\\.|[^"\\])*)\"""", re.DOTALL)
_ANSI_QUOTED = re.compile(r"\$'(?:[^'\\]|\\.)*'", re.DOTALL)
_BACKTICKS = re.compile(r"`((?:[^`\\]|\\.)*)(?:`|\\?\Z)", re.DOTALL)


class _Heredoc(ty.NamedTuple):
    delimiter: str
    tabs_allowed: bool
    quoted: bool


@dataclass
class _Command:
    since: int  # where its text not yet in `parts` begins
    parts: list[str] = field(default_factory=list)
    subshells: int = 0
    in_double_quotes: bool = False


class _Closings:
    """Where each line of a text begins, by its content, to find a heredoc's last line."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.exact: dict[str, list[int]] = {}
        self.tabs_stripped: dict[str, list[int]] = {}

    def _index(self) -> None:
        self.exact, self.tabs_stripped = defaultdict(list), defaultdict(list)
        start = 0
        for line in self.text.split("\n"):
            self.exact[line].append(start)
            self.tabs_stripped[line.lstrip("\t")].append(start)
            start += len(line) + 1

    def between(self, heredoc: _Heredoc, pos: int, end: int) -> int | None:
        if not self.exact:
            self._index()
        lines = self.tabs_stripped if heredoc.tabs_allowed else self.exact
        starts = lines.get(heredoc.delimiter, [])
        found = bisect.bisect_left(starts, pos)
        return starts[found] if found < len(starts) and starts[found] < end else None


class _Text(ty.NamedTuple):
    text: str
    start: int
    end: int
    closings: _Closings  # one for the whole of `text`, whatever part of it this is
    quotes: bool = True  # False in a heredoc's body
    runs: bool = False  # the text is itself a command to give


def _whole(text: str, runs: bool) -> _Text:
    return _Text(text, 0, len(text), _Closings(text), runs=runs)


def _heredoc(match: re.Match[str]) -> _Heredoc:
    word = match[2]
    delimiter = _QUOTING.sub(lambda m: next(g for g in m.groups() if g is not None), word)
    return _Heredoc(delimiter, bool(match[1]), any(c in word for c in "\\'\""))


def _scan(given: _Text, found: deque[_Text]) -> abc.Iterator[str]:
    """The commands in *given*'s `$(...)`, and itself if it `runs`. The texts to scan
    separately, in backticks and heredocs, are added to *found*."""
    text, end = given.text, given.end
    commands = [_Command(given.start)]
    heredocs: list[_Heredoc] = []
    pos = given.start
    word_at = pos  # the last place a word, and so a comment, could begin

    def cut(upto: int, resume: int) -> None:
        commands[-1].parts.append(text[commands[-1].since : upto])
        commands[-1].since = resume

    def line_end() -> int:
        newline = text.find("\n", pos, end)
        return newline if newline >= 0 else end

    while pos < end:
        char, command = text[pos], commands[-1]
        bare = not command.in_double_quotes
        syntax = given.quotes or len(commands) > 1
        if char == "\\":
            pos += 2
        elif text.startswith("$(", pos):
            cut(pos + 2, pos + 2)
            pos += 2
            commands.append(_Command(pos))
            word_at = pos
        elif char == "`" and (ticks := _BACKTICKS.match(text, pos, end)):
            escaped = r"\\([`\\$])" if bare else r'\\([`\\$"])'
            found.append(_whole(re.sub(escaped, r"\1", ticks[1]), runs=True))
            pos = ticks.end()
            cut(ticks.start() + 1, max(pos - 1, ticks.start() + 1))
        elif char == ")" and bare and command.subshells:
            command.subshells -= 1
            pos += 1
            word_at = pos
        elif char == ")" and bare and len(commands) > 1:
            cut(pos, pos)
            yield "".join(commands.pop().parts)
            commands[-1].since = pos
            pos += 1
        elif not syntax:
            pos += 1
        elif char == '"':
            command.in_double_quotes = bare
            pos += 1
        elif not bare:
            pos += 1
        elif char == "(":
            command.subshells += 1
            pos += 1
            word_at = pos
        elif ansi := _ANSI_QUOTED.match(text, pos, end):
            pos = ansi.end()
        elif char == "'":
            closing = text.find("'", pos + 1, end)
            pos = closing + 1 if closing >= 0 else pos + 1
        elif char == "#" and pos == word_at:
            pos = line_end()
        elif text.startswith("<<<", pos):
            pos += 3
        elif heredoc := _HEREDOC.match(text, pos, end):
            heredocs.append(_heredoc(heredoc))
            pos = heredoc.end()
        elif char == "\n" and heredocs:
            pos += 1
            for each in heredocs:
                closing_line = given.closings.between(each, pos, end)
                if closing_line is None:
                    continue
                if not each.quoted:
                    found.append(
                        given._replace(start=pos, end=closing_line, quotes=False, runs=False)
                    )
                cut(pos, closing_line)
                pos = closing_line
                pos = min(line_end() + 1, end)
            heredocs = []
            word_at = pos
        else:
            pos += 1
            if char in " \t\n;&|":
                word_at = pos

    cut(end, end)
    for command in commands if given.runs else commands[1:]:
        yield "".join(command.parts)


def bodies(text: str) -> abc.Iterator[str]:
    """What each substitution in *text* runs, less what those nested in it run, which come
    by themselves. One that is never closed runs to the end."""
    waiting = deque([_whole(text, runs=False)])
    while waiting:
        given = waiting.popleft()
        span = (given.start, given.end)
        if given.text.find("$(", *span) >= 0 or given.text.find("`", *span) >= 0:
            yield from _scan(given, waiting)
        elif given.runs:
            yield given.text
