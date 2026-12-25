"""Find and parse the brief attached to a lemon or stored in a place's `.z/`."""

import dataclasses
import functools
import re
from collections import abc
from pathlib import Path

from .. import home, status_registry
from . import frontmatter, invisible, sections, store

_BRIEF_FILE = re.compile(r"brief(?:-(?P<name>.+))?\.md")
_STATUS = re.compile(r"status:\s*(?P<status>.*)", re.IGNORECASE)
_AREA = re.compile(r"Area:\s*(?P<area>.*)")
_NOW_HEADING = re.compile(r"##\s+now\s*", re.IGNORECASE)
_OLD_QUESTIONS = re.compile(r"##\s+questions\s*", re.IGNORECASE)
_SECTION_END = re.compile(r"#{1,2}\s")


@dataclasses.dataclass(frozen=True)
class Brief:
    path: Path
    name: str  # the <name> in brief-<name>.md; empty for brief.md
    mtime: float
    text: str


@dataclasses.dataclass(frozen=True)
class Parts:
    title: str
    status: str
    raw_status: str
    now: str
    rest: str
    area: str = ""  # the `Area:` line: the part of the project the work is in
    summary: str = ""  # the body of `## Executive Summary of Results`


def notes_dir(start: Path, place: Path | None) -> Path | None:
    """The nearest `.z/` from `start` up to `place`, or `start/.z` if there is none.

    A session's recorded cwd can be a subdirectory of the place it works in. The
    search never leaves the place: a `.z/` above it, or a `start` outside it,
    belongs to some other work, and is None. Without a place, only `start/.z`.
    """
    if place is None:
        return start / ".z"

    if not start.resolve().is_relative_to(place.resolve()):
        return None

    start, place = start.resolve(), place.resolve()
    for directory in (start, *start.parents):
        if (directory / ".z").is_dir():
            return directory / ".z"
        if directory == place:
            break

    return start / ".z"


def load(path: Path) -> Brief:
    return Brief(path, path.stem, path.stat().st_mtime, path.read_text())


def find_briefs(notes: Path) -> list[Brief]:
    """Every brief in a `.z/` directory, newest first."""
    if not notes.is_dir():
        return []

    briefs = [
        Brief(path, match["name"] or "", path.stat().st_mtime, path.read_text())
        for path in notes.iterdir()
        if path.is_file() and (match := _BRIEF_FILE.fullmatch(path.name))
    ]
    return sorted(briefs, key=lambda b: b.mtime, reverse=True)


def pick(briefs: abc.Sequence[Brief], names: abc.Iterable[str]) -> list[Brief]:
    """The brief belonging to one of `names`, else all of them.

    Names are compared case-insensitively against the `<name>` in
    `brief-<name>.md`, in the order given.
    """
    by_name = {b.name.lower(): b for b in briefs if b.name}
    for name in names:
        if brief := by_name.get(name.lower()):
            return [brief]

    return list(briefs)


@functools.lru_cache(maxsize=256)
def _split(text: str, states: tuple[str, ...]) -> Parts:
    title, status, area = "", "", ""
    now: list[str] = []
    questions: list[str] = []  # briefs were once made with this section, mostly left empty
    summary: list[str] = []
    rest: list[str] = []
    within: list[str] | None = None  # the section's own list while inside it
    in_header = True  # above the first `##` heading, where `Status:` and `Area:` go
    for line in sections.projected(frontmatter.legacy(text)).splitlines():
        if within is not None and _SECTION_END.match(line):
            within = None
        if line.startswith("## "):
            in_header = False

        if not title and line.startswith("# "):
            title = line[2:].strip()
        elif in_header and not status and (match := _STATUS.fullmatch(line.strip())):
            status = match["status"]
        elif line.startswith(("Parent:", "Output-Doc:")):
            rest.append(line)  # template metadata, whether it sits above Now or below
        elif in_header and not area and (match := _AREA.fullmatch(line.rstrip())):
            area = match["area"]  # the card shows it, so the body doesn't
        elif _NOW_HEADING.fullmatch(invisible.removed(line)):
            within = now
        elif _OLD_QUESTIONS.fullmatch(invisible.removed(line)):
            within = questions
        elif line.lower() == "## executive summary of results":
            within = summary
        elif within is not None:
            within.append(line)
        else:
            rest.append(line)

    state = status_registry.canonical(status.split(maxsplit=1)[0].lower()) if status else ""
    state = state if state in states else ""

    old = ["", "## Questions", *questions] if any(map(str.strip, questions)) else []

    return Parts(
        title,
        state,
        status,
        "\n".join(now).strip(),
        "\n".join([*rest, *old]).strip(),
        area,
        "\n".join(summary).strip(),
    )


def split(text: str) -> Parts:
    return _split(text, store.states())


def age(seconds: float) -> str:
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            return f"{int(seconds // size)}{unit} ago"

    return "just now"


def find(
    attached: abc.Sequence[Path],
    dirs: abc.Sequence[Path],
    place: Path | None,
    names: abc.Sequence[str],
    now: float,
) -> list[Brief] | str:
    """The briefs saying where the work in a place stands, or Markdown saying why none do.

    Briefs attached to the session's lemons come first, and when there are any,
    nothing else is read. Otherwise the first directory holding a brief is used.
    Without a brief anywhere, the first `.z/state.md` (written by lemons before
    compaction) stands in.
    """
    if attached and (paused := home.layout.paused()):
        return f"## Work status\n\n{paused}."

    if attached:
        present = [load(path) for path in attached if path.is_file()]
        if present:
            return sorted(present, key=lambda b: b.mtime, reverse=True)

        missing = ", ".join(f"`{path}`" for path in attached)
        return f"## Work status\n\nThe attached brief {missing} does not exist."

    notes_dirs = [notes for d in dirs if (notes := notes_dir(d, place))]
    for notes in notes_dirs:
        if briefs := pick(find_briefs(notes), names):
            return briefs

    for state in (notes / "state.md" for notes in notes_dirs):
        if not state.is_file():
            continue

        return "\n\n".join(
            [
                "## Work status",
                f"*`.z/state.md`, updated {age(now - state.stat().st_mtime)}*",
                "---",
                state.read_text().strip(),
            ]
        )

    searched = ", ".join(f"`{notes}`" for notes in notes_dirs)
    return f"## Work status\n\nNothing in {searched} says where this work stands."
