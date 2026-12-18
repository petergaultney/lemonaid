"""Split a shell call into its simple commands, closely enough to Bash for a doc trigger
to search each one.

A call splits at `&&`, `||`, `;`, `|` and newlines, but not inside single or double
quotes, `${...}`, `$((...))` or `((...))`. A `#` comment is left out. The commands
inside `$(...)`, backticks, `<(...)`, `>(...)`, a subshell, a `{ ...; }` group and a
`case` arm are simple commands of their own, and a reserved word that starts a command
(`if`, `then`, `do` and the like) is dropped from it. A substitution's commands are
searched besides the text of the command that holds it. A heredoc's body is left out,
from the line after `<<WORD` to the line that is `WORD`, but when `WORD` is unquoted the
substitutions in the body are searched, since Bash runs them. A `\\`-newline is dropped,
as Bash drops it.

Anything that never closes (a quote, `${`, `$((`) counts as a plain character, so it
can't hide the commands after it. Past `_MAX_NESTING` levels of quotes and expansions
inside each other, an opener counts as a plain character too. A call that takes more
than a step budget to scan, which only malformed nesting does, is split at every
separator instead, ignoring quoting, so it can't stall the hook.
"""

import re
import sys
import typing as ty
from collections import abc
from dataclasses import dataclass, field

_SEPARATORS: ty.Final = ("&&", "||", ";", "|", "\n")
_WORD_END: ty.Final = frozenset(" \t\n|&;()<>")
_BLANK_OR_OPERATOR: ty.Final = frozenset(" \t\n;&|()")
_DOUBLE_QUOTED_ESCAPE: ty.Final = re.compile(r"\\([$`\"\\])|\\\n")
_ANSI_C_ESCAPE: ty.Final = re.compile(
    r"\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|U[0-9A-Fa-f]{1,8}|[0-7]{1,3}|c.|.)", re.DOTALL
)
_ANSI_C_LETTER: ty.Final = {
    "a": "\a",
    "b": "\b",
    "e": "\x1b",
    "E": "\x1b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
}
_MAX_NESTING: ty.Final = 100
# A scan that takes more steps than this gives up and splits at every separator, ignoring
# quoting, so a malformed call can't stall the hook.
_STEP_BUDGET_PER_CHAR: ty.Final = 20
_STEP_BUDGET_BASE: ty.Final = 10_000
_FALLBACK_SEPARATOR: ty.Final = re.compile(r"&&|\|\||[;|\n]")
# Characters that never start anything the scanner tracks, so a run of them is one piece.
_PLAIN_RUN: ty.Final = re.compile(r"[^\s;&|()<>'\"\\$`#{}!]+")
_DOUBLE_QUOTED_SPECIAL: ty.Final = re.compile(r'["\\$`]')
_LEADING_RESERVED_WORDS: ty.Final = (
    "if",
    "then",
    "elif",
    "else",
    "fi",
    "while",
    "until",
    "do",
    "done",
    "!",
    "time",
)


class _Heredoc(ty.NamedTuple):
    delimiter: str
    tabs_allowed: bool  # `<<-` strips leading tabs from each body line
    quoted: bool  # a quoted delimiter keeps the body literal: no expansions, no `\`-newline


class _OverBudget(Exception):
    pass


def yield_simple_commands(text: str) -> abc.Iterator[str]:
    scan = _Scan(text)
    try:
        scan.commands_until(0, closer=None)
    except _OverBudget:
        yield from _FALLBACK_SEPARATOR.split(text)
        return
    yield from scan.commands


def _keyword_at(text: str, pos: int, keyword: str) -> bool:
    end = pos + len(keyword)
    return text.startswith(keyword, pos) and (end == len(text) or text[end] in _WORD_END)


def _line_end(text: str, pos: int) -> int:
    newline = text.find("\n", pos)
    return len(text) if newline == -1 else newline


def _decode_ansi_c_escape(match: re.Match[str]) -> str:
    escape = match.group(1)
    if escape[0] in "xuU" and len(escape) > 1:
        code_point = int(escape[1:], 16)
        return chr(code_point) if code_point <= sys.maxunicode else ""
    if escape[0] in "01234567":
        return chr(int(escape, 8) & 0xFF)
    if escape[0] == "c" and len(escape) == 2:
        return chr(ord(escape[1]) & 0x1F)
    return _ANSI_C_LETTER.get(escape, escape)  # `\\`, `\'`, `\"` and `\?` give the character


def _ends_in_line_continuation(line: str) -> bool:
    trailing_backslashes = len(line) - len(line.rstrip("\\"))
    return trailing_backslashes % 2 == 1


@dataclass
class _Command:
    pieces: list[str] = field(default_factory=list)
    started: bool = False  # a piece other than blanks has been added

    def add(self, piece: str) -> None:
        self.pieces.append(piece)
        self.started = self.started or not piece.isspace()

    def word_starts(self) -> bool:
        return not self.pieces or self.pieces[-1] in _BLANK_OR_OPERATOR

    def end(self, commands: list[str]) -> None:
        commands.append("".join(self.pieces))
        self.discard()

    def discard(self) -> None:
        self.pieces.clear()
        self.started = False


@dataclass
class _OpenCase:
    parens_depth: int  # how many `(` were open when the `case` began
    expects_pattern: bool = True


@dataclass
class _Scan:
    text: str
    commands: list[str] = field(default_factory=list)
    nesting: int = 0
    # Where each quote or expansion opener closes (None: never), by kind and position, so a
    # malformed opener is scanned once rather than again for every opener around it.
    extents: dict[tuple[str, int], int | None] = field(default_factory=dict)
    steps: int = 0

    def _spend_step(self) -> None:
        self.steps += 1
        if self.steps > _STEP_BUDGET_PER_CHAR * len(self.text) + _STEP_BUDGET_BASE:
            raise _OverBudget

    def commands_until(self, pos: int, closer: str | None) -> int:
        """Append each simple command from `pos` to `self.commands`; return where the scan
        ended, past the *closer* (`)` or a backtick) that ends a substitution."""
        text = self.text
        command = _Command()
        heredocs: list[_Heredoc] = []
        parens_open_a_command: list[bool] = []  # one per open `(`: True for a subshell
        open_cases: list[_OpenCase] = []
        while pos < len(text):
            self._spend_step()
            char = text[pos]
            word_starts = command.word_starts()
            in_case_pattern = (
                bool(open_cases)
                and open_cases[-1].expects_pattern
                and open_cases[-1].parens_depth == len(parens_open_a_command)
            )

            if char == ")" and in_case_pattern:
                command.discard()  # a pattern isn't a command
                open_cases[-1].expects_pattern = False
                pos += 1
                continue
            if in_case_pattern and char == "|" and not text.startswith("||", pos):
                command.add(char)
                pos += 1
                continue
            if open_cases and text.startswith((";;", ";&"), pos):
                command.end(self.commands)
                open_cases[-1].expects_pattern = True
                pos += 3 if text.startswith(";;&", pos) else 2
                continue
            if char == ")" and parens_open_a_command:
                if parens_open_a_command.pop():
                    command.end(self.commands)
                else:
                    command.add(char)
                pos += 1
                continue
            if closer is not None and char == closer:
                command.end(self.commands)
                return pos + 1

            separator = next((s for s in _SEPARATORS if text.startswith(s, pos)), None)
            if separator is not None:
                command.end(self.commands)
                pos += len(separator)
                if separator == "\n":
                    pos = self._past_heredoc_bodies(pos, heredocs)
                    heredocs = []
                continue
            if text.startswith("\\\n", pos):
                pos += 2
                continue
            if char == "#" and word_starts:
                pos = _line_end(text, pos)
                continue
            if not command.started:
                if char in " \t":
                    command.add(char)
                    pos += 1
                    continue
                leading_word = next(
                    (w for w in ("{", "}", *_LEADING_RESERVED_WORDS) if _keyword_at(text, pos, w)),
                    None,
                )
                if leading_word is not None:
                    pos += len(leading_word)
                    continue
                if _keyword_at(text, pos, "case"):
                    open_cases.append(_OpenCase(parens_depth=len(parens_open_a_command)))
                elif _keyword_at(text, pos, "esac") and open_cases:
                    open_cases.pop()
                    pos += len("esac")
                    continue
                elif char == "(" and not in_case_pattern and not text.startswith("((", pos):
                    parens_open_a_command.append(True)
                    pos += 1
                    continue

            plain_run = _PLAIN_RUN.match(text, pos)
            if plain_run is not None:
                command.add(plain_run.group())
                pos = plain_run.end()
                continue

            end = pos + 1
            quoted_or_expansion_end = self._past_quoted_or_expansion(pos)
            if quoted_or_expansion_end is not None:
                end = quoted_or_expansion_end
            elif word_starts and text.startswith("((", pos):
                end = self._past_parens(pos) or pos + 1
            elif text.startswith("<<<", pos):
                end = pos + 3
            elif text.startswith("<<", pos):
                heredoc, end = self._read_heredoc_opener(pos)
                if heredoc is not None:
                    heredocs.append(heredoc)
            elif char == "(" and in_case_pattern:
                end = pos + 1  # a pattern's optional opening paren
            elif char == "(":
                parens_open_a_command.append(False)
            command.add(text[pos:end])
            pos = end
        command.end(self.commands)
        return pos

    def _past_parens(self, pos: int) -> int | None:
        """Where the `(` at `pos` is closed, counting nested ones, or None if it never is."""
        text = self.text
        depth = 0
        for index in range(pos, len(text)):
            self._spend_step()
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    return index + 1
        return None

    def _closing_quote(self, pos: int, quote: str) -> int | None:
        """Where the quote opening at `pos` closes, stepping over backslash escapes."""
        text = self.text
        index = pos + 1
        while index < len(text):
            self._spend_step()
            if text[index] == "\\":
                index += 2
            elif text[index] == quote:
                return index
            else:
                index += 1
        return None

    def _nested(self, opener: str, pos: int, scan: ty.Callable[[], int | None]) -> int | None:
        key = (opener, pos)
        if key in self.extents:
            return self.extents[key]
        if self.nesting >= _MAX_NESTING:
            return None
        self.nesting += 1
        try:
            self.extents[key] = scan()
        finally:
            self.nesting -= 1
        return self.extents[key]

    def _past_quoted_or_expansion(self, pos: int) -> int | None:
        """Where the escape, quoted string or expansion starting at `pos` ends, or None if
        none starts there or it never closes."""
        text = self.text
        if text.startswith("\\", pos):
            return pos + 2
        if text.startswith("'", pos):
            closing = text.find("'", pos + 1)
            return None if closing == -1 else closing + 1
        if text.startswith("$'", pos):
            closing = self._closing_quote(pos + 1, "'")
            return None if closing is None else closing + 1
        if text.startswith('"', pos):
            return self._nested('"', pos, lambda: self._past_double_quoted(pos + 1, len(text), '"'))
        return self._past_expansion(pos)

    def _past_expansion(self, pos: int) -> int | None:
        text = self.text
        if text.startswith("$((", pos):
            return self._past_parens(pos + 1)
        if text.startswith("${", pos):
            return self._nested("${", pos, lambda: self._past_parameter_expansion(pos + 2))
        if text.startswith("$(", pos):
            return self._nested("$(", pos, lambda: self.commands_until(pos + 2, closer=")"))
        if text.startswith(("<(", ">("), pos):  # process substitution
            return self._nested("<(", pos, lambda: self.commands_until(pos + 2, closer=")"))
        if text.startswith("`", pos):
            return self._nested("`", pos, lambda: self.commands_until(pos + 1, closer="`"))
        return None

    def _past_double_quoted(self, pos: int, end: int, terminator: str | None) -> int | None:
        """Where double-quoted text from `pos` ends: past *terminator*, or None if it never
        comes. Without one (a heredoc body), it runs to `end`."""
        text = self.text
        while pos < end:
            self._spend_step()
            special = _DOUBLE_QUOTED_SPECIAL.search(text, pos, end)
            if special is None:
                break
            pos = special.start()
            if text[pos] == terminator:
                return pos + 1
            if text[pos] == "\\":
                pos += 2
            else:
                pos = self._past_expansion(pos) or pos + 1
        return None if terminator else end

    def _past_parameter_expansion(self, pos: int) -> int | None:
        """Where the `${` before `pos` is closed, or None if it never is. Bash counts
        unquoted braces inside it, and steps over quotes and expansions."""
        text = self.text
        depth = 1
        while pos < len(text):
            self._spend_step()
            if text[pos] == "}":
                depth -= 1
                if depth == 0:
                    return pos + 1
                pos += 1
            elif text[pos] == "{":
                depth += 1
                pos += 1
            else:
                pos = self._past_quoted_or_expansion(pos) or pos + 1
        return None

    def _read_heredoc_opener(self, pos: int) -> tuple[_Heredoc | None, int]:
        """The heredoc that `<<` at `pos` opens, and where its delimiter word ends. The word
        runs to the next unquoted blank or operator character; Bash removes its quotes and
        escapes to get the delimiter."""
        text = self.text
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
            ansi_c = text.startswith("$'", end)
            locale = text.startswith('$"', end)
            if ansi_c or locale:
                end += 1
                char = text[end]
            if text.startswith("\\\n", end):
                end += 2
            elif char == "'":
                closing = self._closing_quote(end, "'") if ansi_c else text.find("'", end + 1)
                if closing is None or closing == -1:
                    return None, end
                inside = text[end + 1 : closing]
                delimiter.append(
                    _ANSI_C_ESCAPE.sub(_decode_ansi_c_escape, inside) if ansi_c else inside
                )
                quoted = True
                end = closing + 1
            elif char == '"':
                closing = self._closing_quote(end, '"')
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

    def _past_heredoc_bodies(self, pos: int, heredocs: abc.Iterable[_Heredoc]) -> int:
        """Where the bodies of the heredocs opened on the line before `pos` end, in order.
        A heredoc that never closes runs to the end of the text. The substitutions in an
        unquoted heredoc's body, read as Bash reads it with `\\`-newlines joined, go to
        `self.commands`."""
        text = self.text
        for heredoc in heredocs:
            body_lines: list[str] = []
            while pos < len(text):
                line_end = _line_end(text, pos)
                fragments = [text[pos:line_end]]
                pos = line_end + 1
                while (
                    not heredoc.quoted
                    and _ends_in_line_continuation(fragments[-1])
                    and pos < len(text)
                ):
                    fragments[-1] = fragments[-1][:-1]
                    line_end = _line_end(text, pos)
                    fragments.append(text[pos:line_end])
                    pos = line_end + 1
                line = "".join(fragments)
                if (line.lstrip("\t") if heredoc.tabs_allowed else line) == heredoc.delimiter:
                    break
                body_lines.append(line)
            if not heredoc.quoted and body_lines and self.nesting < _MAX_NESTING:
                body = "\n".join(body_lines)
                body_scan = _Scan(body, nesting=self.nesting + 1)
                body_scan._past_double_quoted(0, len(body), terminator=None)
                self.commands.extend(body_scan.commands)
        return min(pos, len(text))
