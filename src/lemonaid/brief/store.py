"""Brief files in `~/.lemons/brief/`: naming, creating, and the two edits a worker makes.

Everything but the `Status:` line and the `## Now` section is left as written,
so sections other tools add (such as `## Waiters`) survive every edit here.

Only files inside `briefs_dir()` count as briefs. Lemonaid writes to them for
sandboxed lemons (a Codex exec-policy rule runs `lemonaid brief ...` outside
the sandbox), so the folder is the boundary of what those commands can touch.
Until `lemonaid home migrate` has run, that folder is `~/.brief-lemons/`.
"""

import datetime
import os
import re
import tempfile
from collections import abc
from pathlib import Path

from .. import config, home, status_registry
from . import frontmatter, frontmatter_edit, invisible, name_words, names, responsible

# Statuses lemons once set by hand, now read as no status.
RETIRED = ("working", "waiting")
CLEAR = "clear"

_EDIT_ATTEMPTS = 5


def states() -> tuple[str, ...]:
    """The status words a lemon may set, from the config. Without one, the inbox shows the
    lemon's own state (active, idle, deaf or dead); see `lemonaid brief statuses`."""
    return status_registry.names(config.brief_statuses())


_STATUS_LINE = re.compile(r"status:\s*.*", re.IGNORECASE)
_NOW_HEADING = re.compile(r"##\s+now\s*", re.IGNORECASE)
_SECTION = re.compile(r"#{1,2}\s")

_TEMPLATE = """\
# {title}

Brief-ID: {lemon_id}

type: Brief

{created}## Now

- Starting.

## Questions

## Next

## PRs

## Docs

## Done

## Goal

## Context

## Acceptance Criteria

## Limits

## Watching

"""


def briefs_dir() -> Path:
    override = os.environ.get("LEMONAID_BRIEFS_DIR")
    return Path(override) if override else home.layout.briefs_dir()


def resolve(name: str) -> Path:
    """A brief named on the command line: relative names are inside `briefs_dir()`."""
    path = Path(name).expanduser()
    if not path.is_absolute():
        path = briefs_dir() / path
        if not path.suffix:
            path = path.with_suffix(".md")

    return path.resolve()


def outside_error(path: Path) -> str:
    """Why *path* can't be a brief, or "" if its real path is inside `briefs_dir()`."""
    if paused := home.layout.paused():
        return paused

    if path.resolve().is_relative_to(briefs_dir().resolve()):
        return ""

    return f"{path} is not inside {briefs_dir()}; briefs live there"


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60].strip("-") or "brief"


def lemon_id_slug(path: Path) -> str:
    """The readable part of a Lemon-ID for the brief at *path*, before its WordyBin."""
    readable = slug(re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem))
    if len(readable) <= 40:
        return readable

    prefix = readable[:40]
    return (prefix.rsplit("-", 1)[0] if "-" in prefix else prefix).rstrip("-") or "brief"


def new_lemon_id(
    path: Path,
    held: abc.Container[str] = frozenset(),
    words: name_words.Words = name_words.NONE,
) -> str:
    """Give a brief a short name plus a new name from `names`, none of those in *held*."""
    return names.join_id(names.new(held, words), lemon_id_slug(path))


def create_named(
    name: str,
    today: datetime.date,
    text: abc.Callable[[Path], str],
    responsible_parties: abc.Sequence[str] = (),
) -> Path:
    """A new brief `<date>-<name>.md` holding *text* of its path. Never overwrites.

    *text* is written with header lines; they go into the new brief's frontmatter.
    """
    with home.guard.operation():
        directory = briefs_dir()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{today.isoformat()}-{name}.md"
        content = frontmatter_edit.carried(
            text(path),
            "",
            frontmatter_edit.Defaults(today, tuple(responsible_parties) or responsible.default()),
        )  # a failure here leaves no empty file
        with path.open("x") as f:
            f.write(content)

    return path.resolve()


def create(
    title: str,
    today: datetime.date,
    words: name_words.Words = name_words.NONE,
    created: abc.Callable[[str], str] = lambda lemon_id: "",
) -> Path:
    """A new brief from the template, named `<date>-<slug>.md`. Never overwrites.

    *created* gives the `created:` line for the new brief's Lemon-ID.
    """

    def text(path: Path) -> str:
        lemon_id = new_lemon_id(path, words=words)
        line = created(lemon_id)
        return _TEMPLATE.format(
            title=title.strip(), lemon_id=lemon_id, created=f"{line}\n\n" if line else ""
        )

    return create_named(slug(title), today, text)


class ChangedUnderneath(Exception):
    pass


def _replace(path: Path, text: str, *, unless_changed_from: str | None = None) -> bool:
    """Write *path* whole, so a reader never sees half of it.

    With *unless_changed_from*, the rename happens only if the file still reads
    that text once the new text is on disk; returns whether it happened.
    """
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(temp, path.stat().st_mode & 0o7777)
        with home.guard.replacing():
            if unless_changed_from is not None and path.read_text() != unless_changed_from:
                Path(temp).unlink(missing_ok=True)
                return False

            os.replace(temp, path)
            return True
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def _defaults(path: Path) -> frontmatter_edit.Defaults:
    """What a brief's new block says about its creation: its filename's date, else its mtime's."""
    return frontmatter_edit.Defaults(
        frontmatter_edit.created_on(path.name) or datetime.date.fromtimestamp(path.stat().st_mtime),
        responsible.default(),
    )


def edit(
    path: Path,
    change: abc.Callable[[str], str],
    editor: str = "",
    *,
    migrate: bool = True,
    convert: bool = False,
    written: abc.Callable[[str, str], None] | None = None,
) -> None:
    """Apply *change* to the file's text, re-applying it if the file is saved meanwhile.

    The brief is often open in an editor. The new text is written to a temp file
    first and the brief is compared with what *change* saw just before the
    rename, under a lock every edit here takes, so only another program's save
    between that comparison and the rename is lost; the edits here touch one section, so re-applying them to the newer text
    keeps both.

    *change* sees the brief with header lines (see `frontmatter`), and its result
    goes back into frontmatter, so a brief without a block gets one here unless
    *migrate* is false; *convert* gives it one even when *change* changes nothing.
    An HTML comment that ends the brief, such as a comment tool's threads, stays last.
    *editor* joins the block's `contributors`. *written* gets the file's text before and
    after, once it is written. Raises ValueError for a block that isn't valid YAML, or for a
    brief whose closing HTML comment can't be told apart from the text before it.
    """
    with home.guard.operation():
        for _ in range(_EDIT_ATTEMPTS):
            before = path.read_text()
            frontmatter.fields(before)
            shown, ending = invisible.ending(frontmatter.legacy(before))
            changed = change(shown)
            if not ending and invisible.may_end(shown) and changed != shown:
                raise ValueError(
                    "the brief ends in an HTML comment that starts inside its text, such as after"
                    " an unclosed `<!--`; close or remove that opener by hand first, so the edit"
                    " can't take the comment at the end with it"
                )
            if ending:
                gap = shown[len(shown.rstrip("\n")) :]
                shown, changed = shown + ending, changed.rstrip("\n") + gap + ending
            if changed == shown and not (convert and not frontmatter.has_block(before)):
                return  # a rewrite would move the mtime that says when the brief last changed

            if not migrate and not frontmatter.has_block(before):
                after = changed
            else:
                after = frontmatter_edit.with_editor(
                    frontmatter_edit.carried(changed, before, _defaults(path)), editor
                )
            if after == before:
                return

            if _replace(path, after, unless_changed_from=before):
                if written:
                    written(before, after)
                return

    raise ChangedUnderneath(f"{path} kept changing while it was being edited; try again")


def _without_status(lines: list[str], i: int) -> str:
    """*lines* less the `Status:` line at *i* and the blank line that set it apart."""
    end = i + 1 if i + 1 < len(lines) and lines[i + 1].strip() else i + 2
    return "\n".join([*lines[:i], *lines[end:]]).rstrip("\n") + "\n"


def header_end(lines: list[str]) -> int:
    """The index of the first section heading after the title, or the line count."""
    return next(
        (i for i in range(1, len(lines)) if _SECTION.match(invisible.removed(lines[i]))), len(lines)
    )


def with_status(text: str, state: str) -> str:
    """Set the header's `Status:` line (above the first section); `CLEAR` removes it."""
    line = f"Status: {state}"
    lines = text.splitlines()
    for i, existing in enumerate(lines[: header_end(lines)]):
        if _STATUS_LINE.fullmatch(existing.strip()):
            if state == CLEAR:
                return _without_status(lines, i)

            return "\n".join([*lines[:i], line, *lines[i + 1 :]]) + "\n"

    if state == CLEAR:
        return text

    title_end = 1 if lines and lines[0].startswith("# ") else 0
    return "\n".join([*lines[:title_end], "", line, *lines[title_end:]]).lstrip("\n") + "\n"


def with_now(text: str, now: str) -> str:
    """*text* with its `## Now` section's body replaced.

    A missing one goes after the header lines (`Status:`, `Parent:`, `Area:`), so
    they stay outside it.
    """
    lines = text.splitlines()
    body = [*now.strip().splitlines(), ""]
    start = next(
        (i for i, line in enumerate(lines) if _NOW_HEADING.fullmatch(invisible.removed(line))), None
    )
    if start is None:
        status = next(
            (i + 1 for i, line in enumerate(lines) if _STATUS_LINE.fullmatch(line.strip())),
            1 if lines and lines[0].startswith("# ") else 0,
        )
        at = next(
            (i for i in range(status, len(lines)) if _SECTION.match(invisible.removed(lines[i]))),
            len(lines),
        )
        head = lines[:at]
        while head and not head[-1].strip():
            head.pop()
        return "\n".join([*head, "", "## Now", *body, *lines[at:]]).rstrip("\n") + "\n"

    end = next(
        (i for i in range(start + 1, len(lines)) if _SECTION.match(invisible.removed(lines[i]))),
        len(lines),
    )
    return "\n".join([*lines[: start + 1], *body, *lines[end:]]).rstrip("\n") + "\n"
