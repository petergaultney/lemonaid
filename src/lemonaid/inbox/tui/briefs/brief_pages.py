"""A brief's line of its lemon's pages, under its card, each a link that opens it (docs/pages.md)."""

from ....brief import render
from ....pages import store, where


def markdown(section: render.Section) -> str:
    """A link to each of the brief's pages, after `Pages:`, or "" without any."""
    found = store.of(section.path.stem) if section.path else []
    if not found:
        return ""

    return "**Pages:** " + " · ".join(f"[{page.name}]({where.link(page)})" for page in found)
