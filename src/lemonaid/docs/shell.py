"""Split a shell call into its simple commands, closely enough to Bash for a doc trigger
to search each one.

A call splits at `&&`, `||`, `;`, `|` and newlines, but not inside single or double
quotes, `${...}` or `$((...))`. A `#` comment is left out. The commands inside a
`$(...)`, quoted or not, are simple commands of their own, besides the text of the
command that holds them. A heredoc's body is left out, from the line after `<<WORD` to
the line that is `WORD`. A `\\`-newline is dropped, as Bash drops it. A quote that never
closes counts as a plain character, so it can't hide the commands after it.

Anything else (backticks, a subshell outside `$(...)`, `case`) is plain text.
"""

import re
import typing as ty
from collections import abc

_SEPARATORS: ty.Final = ("&&", "||", ";", "|", "\n")
_WORD_END: ty.Final = frozenset(" \t\n|&;()<>")
_COMMENT_MAY_FOLLOW: ty.Final = frozenset(" \t\n;&|(")
_DOUBLE_QUOTED_ESCAPE: ty.Final = re.compile(r"\\([$`\"\\])|\\\n")


class _Heredoc(ty.NamedTuple):
    delimiter: str
    tabs_allowed: bool  # `<<-` strips leading tabs from each body line
    quoted: bool  # a quoted delimiter keeps `\`-newline in the body as text


def yield_simple_commands(text: str) -> abc.Iterator[str]:
    commands: list[str] = []
    _scan_commands(text, 0, commands, in_substitution=False)
    yield from commands


def _scan_commands(text: str, pos: int, commands: list[str], *, in_substitution: bool) -> int:
    """Append each simple command from `pos` to `commands`; return where the scan ended,
    past the `)` that closes a substitution."""
    part: list[str] = []
    heredocs: list[_Heredoc] = []
    open_parens = 0  # subshells opened inside a substitution
    while pos < len(text):
        char = text[pos]
        if in_substitution and char == ")" and open_parens == 0:
            commands.append("".join(part))
            return pos + 1
        separator = next((s for s in _SEPARATORS if text.startswith(s, pos)), None)
        if separator is not None:
            commands.append("".join(part))
            part = []
            pos += len(separator)
            if separator == "\n":
                pos = _past_heredoc_bodies(text, pos, heredocs)
                heredocs = []
            continue
        if text.startswith("\\\n", pos):
            pos += 2
            continue
        starts_word = not part or part[-1][-1] in _COMMENT_MAY_FOLLOW
        if char == "#" and starts_word:
            pos = _line_end(text, pos)
            continue

        end = pos + 1
        quoted_or_expansion_end = _past_quoted_or_expansion(text, pos, commands)
        if quoted_or_expansion_end is not None:
            end = quoted_or_expansion_end
        elif text.startswith("<<<", pos):
            end = pos + 3
        elif text.startswith("<<", pos):
            heredoc, end = _read_heredoc_opener(text, pos)
            if heredoc is not None:
                heredocs.append(heredoc)
        elif in_substitution and char == "(":
            open_parens += 1
        elif in_substitution and char == ")":
            open_parens -= 1
        part.append(text[pos:end])
        pos = end
    commands.append("".join(part))
    return pos


def _line_end(text: str, pos: int) -> int:
    newline = text.find("\n", pos)
    return len(text) if newline == -1 else newline


def _past_quoted_or_expansion(text: str, pos: int, commands: list[str]) -> int | None:
    """Where the escape, quoted string or expansion starting at `pos` ends, or None if
    none starts there or it never closes. Commands in a `$(...)` it holds go to
    `commands`."""
    if text.startswith("\\", pos):
        return pos + 2
    if text.startswith("'", pos):
        closing = text.find("'", pos + 1)
        return None if closing == -1 else closing + 1
    if text.startswith("$'", pos):
        closing = _closing_quote(text, pos + 1, "'")
        return None if closing is None else closing + 1
    if text.startswith('"', pos):
        return _past_double_quotes(text, pos, commands)
    return _past_expansion(text, pos, commands)


def _past_expansion(text: str, pos: int, commands: list[str]) -> int | None:
    if text.startswith("$((", pos):
        return _past_arithmetic(text, pos)
    if text.startswith("${", pos):
        return _past_parameter_expansion(text, pos, commands)
    if text.startswith("$(", pos):
        return _scan_commands(text, pos + 2, commands, in_substitution=True)
    return None


def _past_double_quotes(text: str, pos: int, commands: list[str]) -> int | None:
    """Where the double-quoted string opening at `pos` ends, or None if it never closes."""
    pos += 1
    while pos < len(text):
        if text[pos] == '"':
            return pos + 1
        if text[pos] == "\\":
            pos += 2
        else:
            pos = _past_expansion(text, pos, commands) or pos + 1
    return None


def _past_arithmetic(text: str, pos: int) -> int | None:
    depth = 0
    for index in range(pos + 1, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index + 1
    return None


def _past_parameter_expansion(text: str, pos: int, commands: list[str]) -> int | None:
    """Where the `${` at `pos` is closed, or None if it never is. Bash counts unquoted
    braces inside it, and steps over quotes and expansions."""
    depth = 1
    pos += 2
    while pos < len(text):
        if text[pos] == "}":
            depth -= 1
            if depth == 0:
                return pos + 1
            pos += 1
        elif text[pos] == "{":
            depth += 1
            pos += 1
        else:
            pos = _past_quoted_or_expansion(text, pos, commands) or pos + 1
    return None


def _read_heredoc_opener(text: str, pos: int) -> tuple[_Heredoc | None, int]:
    """The heredoc that `<<` at `pos` opens, and where its delimiter word ends. The word
    runs to the next unquoted blank or operator character; Bash removes its quotes and
    escapes to get the delimiter."""
    word_start = pos + 2
    tabs_allowed = text.startswith("-", word_start)
    if tabs_allowed:
        word_start += 1
    while word_start < len(text) and (
        text[word_start] in " \t" or text.startswith("\\\n", word_start)
    ):
        word_start += 2 if text[word_start] == "\\" else 1

    delimiter: list[str] = []
    quoted = False
    end = word_start
    while end < len(text) and text[end] not in _WORD_END:
        char = text[end]
        if text.startswith("\\\n", end):
            end += 2
        elif char == "'":
            closing = text.find("'", end + 1)
            if closing == -1:
                return None, end
            delimiter.append(text[end + 1 : closing])
            quoted = True
            end = closing + 1
        elif char == '"':
            closing = _closing_quote(text, end, '"')
            if closing is None:
                return None, end
            delimiter.append(_DOUBLE_QUOTED_ESCAPE.sub(r"\1", text[end + 1 : closing]))
            quoted = True
            end = closing + 1
        elif char == "\\" and end + 1 < len(text):
            delimiter.append(text[end + 1])
            quoted = True
            end += 2
        else:
            delimiter.append(char)
            end += 1
    if not delimiter and not quoted:
        return None, end
    return _Heredoc("".join(delimiter), tabs_allowed, quoted), end


def _closing_quote(text: str, pos: int, quote: str) -> int | None:
    """Where the quote opening at `pos` closes, stepping over backslash escapes."""
    index = pos + 1
    while index < len(text):
        if text[index] == "\\":
            index += 2
        elif text[index] == quote:
            return index
        else:
            index += 1
    return None


def _ends_in_line_continuation(line: str) -> bool:
    trailing_backslashes = len(line) - len(line.rstrip("\\"))
    return trailing_backslashes % 2 == 1


def _past_heredoc_bodies(text: str, pos: int, heredocs: abc.Iterable[_Heredoc]) -> int:
    """Where the bodies of the heredocs opened on the line before `pos` end, in order.
    A heredoc that never closes runs to the end of the text."""
    for heredoc in heredocs:
        while pos < len(text):
            line_end = _line_end(text, pos)
            line = text[pos:line_end]
            pos = line_end + 1
            while not heredoc.quoted and _ends_in_line_continuation(line) and pos < len(text):
                line_end = _line_end(text, pos)
                line = line[:-1] + text[pos:line_end]
                pos = line_end + 1
            if (line.lstrip("\t") if heredoc.tabs_allowed else line) == heredoc.delimiter:
                break
    return min(pos, len(text))
