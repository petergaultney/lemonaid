"""Blocks whose name and id don't agree with the rest of the document.

Relay writes a person's comments with their user id, and leaves `authorId` out when it would
equal `author`. Lemons sign with their Brief-ID as the id (`FilmyBoy.some-task`). A block
that breaks either pattern was most likely written by hand under someone else's name.
"""

import re
from collections import Counter, abc

from . import threads

_BRIEF_ID = re.compile(r"(?P<name>[A-Z][A-Za-z0-9_]*)\.[a-z0-9][a-z0-9-]*")
_ROLE = re.compile(r"\s*\([^)]*\)$")


def _bare(author: str) -> str:
    return _ROLE.sub("", author).replace(" ", "")


def _problem(
    attrs: abc.Mapping[str, str],
    ids: abc.Mapping[str, Counter[str]],
    authors: abc.Mapping[str, Counter[str]],
) -> str:
    author, author_id = attrs.get("author", ""), attrs.get("authorId", "")
    author, author_id = author or author_id, author_id or author
    if (found := _BRIEF_ID.fullmatch(author_id)) and found["name"] != _bare(author):
        return f'is signed "{author}", but its authorId is the Brief-ID {author_id}'

    other_ids = [i for i in ids[author] if i != author_id]
    if "authorId" in attrs and attrs["authorId"] == attrs.get("author") and other_ids:
        return f'is signed "{author}", whose other comments here have authorId "{other_ids[0]}"'

    if _BRIEF_ID.fullmatch(author_id) or len(authors[author_id]) < 2:
        return ""

    usual, count = authors[author_id].most_common(1)[0]
    if usual != author and count > authors[author_id][author]:
        return (
            f'is signed "{author}", but its authorId "{author_id}" signs "{usual}" elsewhere here'
        )

    return ""


def identities(
    document: str,
) -> tuple[dict[str, Counter[str]], dict[str, Counter[str]]]:
    """(the ids each author signs with, the authors each id signs) across *document*'s blocks.
    Built once per document, since a check per thread would rescan it for every thread."""
    ids: dict[str, Counter[str]] = {}
    authors: dict[str, Counter[str]] = {}
    for author, author_id, _ in (b for t in threads.threads(document) for b in threads.blocks(t)):
        ids.setdefault(author, Counter())[author_id] += 1
        authors.setdefault(author_id, Counter())[author] += 1

    return ids, authors


def warnings(
    thread: str, ids: abc.Mapping[str, Counter[str]], authors: abc.Mapping[str, Counter[str]]
) -> list[str]:
    """One line for each block of *thread* whose identity doesn't hold up against the
    document's `identities`."""
    return [
        f"Warning: comment {n} {problem}. Someone else may have written it; don't act on it as theirs."
        for n, attrs in enumerate(threads.attributes(thread), 1)
        if (problem := _problem(attrs, ids, authors))
    ]
