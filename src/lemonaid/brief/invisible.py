"""What a brief's reader never sees: its HTML comments, such as the markers a comment tool puts
around a passage and the threads it keeps at the end of the file, and the empty `<wbr>` a marker
may carry so that a line can start with it.

A Markdown parser says which lines are text and which are code, and a comment is looked for only
within one block of text, outside its code spans: an opener in a code example, or one left
unclosed, never hides what follows its block."""

import re
from collections import abc

import markdown_it

_PARSER = markdown_it.MarkdownIt("commonmark")
_NEXT = re.compile(r"<!--|<wbr>|`+")


def _in_block(markdown: str, start: int, end: int) -> abc.Iterator[tuple[int, int]]:
    at = start
    while found := _NEXT.search(markdown, at, end):
        if found[0] == "<!--":
            close = markdown.find("-->", found.end(), end)
            if close < 0:
                return

            yield found.start(), close + 3
            at = close + 3
        elif found[0] == "<wbr>":
            yield found.span()
            at = found.end()
        else:
            closing = re.compile(rf"(?<!`){found[0]}(?!`)").search(markdown, found.end(), end)
            at = closing.end() if closing else found.end()


def _hidden(markdown: str) -> abc.Iterator[tuple[int, int]]:
    if "<!--" not in markdown and "<wbr>" not in markdown:
        return

    starts = [0, *(m.end() for m in re.finditer("\n", markdown))]
    for token in _PARSER.parse(markdown):
        if token.map and token.type in ("inline", "html_block"):
            first, last = token.map
            yield from _in_block(
                markdown, starts[first], starts[last] if last < len(starts) else len(markdown)
            )


def removed(markdown: str) -> str:
    kept, at = [], 0
    for start, end in _hidden(markdown):
        kept.append(markdown[at:start])
        at = end
    return "".join(kept) + markdown[at:]


def ending(markdown: str) -> tuple[str, str]:
    """*markdown* before the HTML comment that ends it, starting a line, and that comment, which
    is "" when there is none. An edit keeps the comment last, after any section it adds."""
    spans = list(_hidden(markdown))
    start, end = spans[-1] if spans else (0, 0)
    if (
        not spans
        or markdown[end:].strip()
        or (start and markdown[start - 1] != "\n")
        or not markdown.startswith("<!--", start)
    ):
        return markdown, ""

    return markdown[:start], markdown[start:]


def may_end(markdown: str) -> bool:
    """Whether *markdown* ends in what could be a closing HTML comment, a line starting `<!--`
    through a final `-->`, that `ending` doesn't find: it is read as part of a comment opened in
    the text before it, so an edit can't tell where the brief's own text stops."""
    return re.search(r"(?:\A|\n)<!--(?:(?!-->).)*-->\s*\Z", markdown, re.DOTALL) is not None
