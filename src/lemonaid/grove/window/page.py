"""The grove window's page, as one HTML string with its scripts inlined."""

import json
import re
from importlib import resources

_INCLUDE = re.compile(r'<script src="([\w.-]+\.js)"></script>')


def script_json(value: object) -> str:
    """*value* as JSON that can't end the inline script it sits in."""
    return json.dumps(value).replace("<", "\\u003c")


def static_text(name: str) -> str:
    return resources.files(__package__).joinpath("static", name).read_text()


def html() -> str:
    page = static_text("page.html")

    # pywebview loads the page from a string, which has nowhere to fetch a relative script from.
    return _INCLUDE.sub(lambda m: f"<script>\n{static_text(m[1])}</script>", page)
