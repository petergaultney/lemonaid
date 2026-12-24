"""Whether a doc's trigger matches what a lemon is doing.

A `command` regex is searched in each simple command of a shell line, split at `&&`,
`||`, `;`, `|` and newlines, after any leading `NAME=value` assignments, so
`^gh pr create` matches `cd repo && GH_HOST=x gh pr create`. The split ignores quoting;
a quoted separator splits too. Before it, we drop the body of each heredoc whose delimiter
is a quoted word (`<<'EOF'`, `<<"EOF"`, `<<-'EOF'`): Bash runs nothing in such a body. We
drop it only when we are sure of it; from the first line we can't be sure of, every line
is kept (see `_read_line`). What a `$(...)` or backticks run is searched as commands of its
own too, so `^gh pr create` also matches `url=$(gh pr create)`.

A `prompt` regex is searched in the user's message.

An `edit` or `create` glob matches a written path: `*` and `?` within one folder, `**`
across folders. A glob starting with `/` or `~` matches from the root; any other matches
at any depth, so `*.py` matches every Python file.
"""

import bisect
import functools
import os
import re
import typing as ty
from collections import abc, defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import frontmatter, substitutions

_SEPARATOR = re.compile(r"&&|\|\||[;|\n]")
# A heredoc opener we are sure of: a quoted delimiter that is a whole word, like `<<'EOF'`.
_QUOTED_HEREDOC_OPENER = re.compile(
    r"""<<(-?)[ \t]*(['"])([A-Za-z_][A-Za-z0-9_]*)\2(?=[ \t;&|<>()]|$)"""
)
_BEFORE_A_COMMENT = frozenset(" \t;&|(")
_ASSIGNMENT = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+")
_GLOB_PART = re.compile(r"(\*\*/|\*\*|\*|\?)")
_GLOB = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}


@dataclass(frozen=True)
class Action:
    commands: tuple[str, ...] = ()
    written: tuple[Path, ...] = ()
    created: tuple[Path, ...] = ()
    prompt: str = ""


class _QuotedHeredoc(ty.NamedTuple):
    delimiter: str
    tabs_allowed: bool  # `<<-` strips leading tabs from the closing line


class _Line(ty.NamedTuple):
    heredocs: tuple[_QuotedHeredoc, ...]  # the quoted heredocs it opens
    open_quote: str | None  # a quote still open at its end


def _read_line(line: str, open_quote: str | None) -> _Line | None:
    """The quoted heredocs *line* opens outside quotes and comments, starting inside
    *open_quote*; None when we can't be sure what it opens: any other heredoc, a line
    continuation, a backtick, `$'`, an unquoted `(` (a subshell, arithmetic, or a command
    or process substitution in any shell's spelling), or a `${` or `$(` anywhere. We don't
    parse those; we stop trusting the rest of the command at them."""
    heredocs: list[_QuotedHeredoc] = []
    quote = open_quote
    word_starts = quote is None  # a `#` here would begin a comment
    pos = 0
    while pos < len(line):
        char = line[pos]
        if line.startswith(("${", "$("), pos):
            return None
        if quote == "'":
            quote = None if char == "'" else quote
            pos += 1
        elif quote == '"':
            if char == "`":
                return None
            quote = None if char == '"' else quote
            pos += 2 if char == "\\" else 1
        elif char == "\\":
            if pos == len(line) - 1:
                return None
            pos += 2  # an escaped blank doesn't start a new word
        elif char in "`(" or line.startswith("$'", pos):
            return None
        elif char in "'\"":
            quote = char
            pos += 1
        elif char == "#" and word_starts:
            break
        elif line.startswith("<<<", pos):
            pos += 3
        elif line.startswith("<<", pos):
            opener = _QUOTED_HEREDOC_OPENER.match(line, pos)
            if opener is None:
                return None
            heredocs.append(_QuotedHeredoc(opener[3], tabs_allowed=bool(opener[1])))
            pos = opener.end()
        else:
            pos += 1
            word_starts = char in _BEFORE_A_COMMENT
            continue
        word_starts = False
    return _Line(tuple(heredocs), quote)


class _LineIndex:
    """Where each line of a command is, exactly and with leading tabs stripped (for
    `<<-`), so finding a heredoc's closing line doesn't rescan the lines after it."""

    def __init__(self, lines: list[str]) -> None:
        self.exact: dict[str, list[int]] = defaultdict(list)
        self.tabs_stripped: dict[str, list[int]] = defaultdict(list)
        for index, line in enumerate(lines):
            self.exact[line].append(index)
            self.tabs_stripped[line.lstrip("\t")].append(index)

    def first_at_or_after(self, line: str, start: int, *, tabs_allowed: bool) -> int | None:
        indices = (self.tabs_stripped if tabs_allowed else self.exact).get(line, [])
        position = bisect.bisect_left(indices, start)
        return indices[position] if position < len(indices) else None


def _past_bodies(
    heredocs: abc.Iterable[_QuotedHeredoc], start: int, index: _LineIndex
) -> int | None:
    """The line after the bodies of *heredocs*, which begin at line `start`, in order;
    None if a closing line is missing."""
    for heredoc in heredocs:
        closing = index.first_at_or_after(
            heredoc.delimiter, start, tabs_allowed=heredoc.tabs_allowed
        )
        if closing is None:
            return None
        start = closing + 1
    return start


def _without_quoted_heredoc_bodies(command: str) -> str:
    """*command* less the bodies of its quoted heredocs. From the first line whose heredocs
    or quoting we can't be sure of, every line is kept, so a misread opener can't hide a
    command."""
    if "<<" not in command:
        return command
    lines = command.split("\n")
    line_index = _LineIndex(lines)
    kept: list[str] = []
    open_quote: str | None = None
    index = 0
    while index < len(lines):
        read = _read_line(lines[index], open_quote)
        kept.append(lines[index])
        index += 1
        if read is None:
            break
        open_quote = read.open_quote
        if not read.heredocs:
            continue
        past_bodies = None if open_quote else _past_bodies(read.heredocs, index, line_index)
        if past_bodies is None:
            break
        index = past_bodies
    return "\n".join([*kept, *lines[index:]])


@functools.lru_cache(maxsize=8)  # every trigger is matched against the same few commands
def _parts(command: str) -> tuple[str, ...]:
    return tuple(
        _ASSIGNMENT.sub("", part.strip())
        for run in (command, *substitutions.bodies(command))
        for part in _SEPARATOR.split(_without_quoted_heredoc_bodies(run))
    )


def _simple(commands: abc.Iterable[str]) -> abc.Iterator[str]:
    for command in commands:
        yield from _parts(command)


@functools.cache
def _glob_regex(pattern: str) -> re.Pattern[str]:
    anchored = os.path.expanduser(pattern)
    if not anchored.startswith("/"):
        anchored = f"**/{anchored}"
    return re.compile("".join(_GLOB.get(p, re.escape(p)) for p in _GLOB_PART.split(anchored)))


def glob(pattern: str, path: Path | str) -> bool:
    return _glob_regex(pattern).fullmatch(str(path)) is not None


def _searched(pattern: str, texts: abc.Iterable[str]) -> bool:
    try:
        return any(re.search(pattern, text) for text in texts)
    except re.error:
        return False  # the index logged it when it was built


def matches(trigger: frontmatter.Trigger, action: Action) -> bool:
    if trigger.kind == "command":
        return _searched(trigger.pattern, _simple(action.commands))
    if trigger.kind == "prompt":
        return _searched(trigger.pattern, [action.prompt] if action.prompt else [])

    paths = {"edit": action.written, "create": action.created}.get(trigger.kind, ())
    return any(glob(trigger.pattern, path) for path in paths)
