"""A brief view's line of its lemons' pages, each a link that opens it (docs/pages.md)."""

from ....brief import render
from ....pages import store, where


def markdown(shown: render.View) -> str:
    """A link to each page of the briefs shown, after `Pages:`, or "" without any."""
    found = [page for s in shown.sections if s.path for page in store.of(s.path.stem)]
    if not found:
        return ""

    return "Pages: " + " · ".join(f"[{page.name}]({where.link(page)})" for page in found)
