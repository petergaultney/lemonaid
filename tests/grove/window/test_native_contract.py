"""The pages call methods on the window's own Python object; a window whose object lacks one must
not be served a page that calls it unguarded."""

import ast
import re
from pathlib import Path

from lemonaid.grove.window import api

_SRC = Path(api.__file__).parents[2]
_WINDOW_PAGES = sorted(
    page for page in (_SRC / "grove/window/static").iterdir() if page.suffix in {".html", ".js"}
)
_ALL_PAGES = [*_WINDOW_PAGES, *sorted((_SRC / "stand").glob("*.js"))]

_REMOTE_OBJECT = r"(?:\bnative(?:\(\))?|\bgroveNative)"
_GUARDS = (  # a name the page checks for before it calls it
    rf"{_REMOTE_OBJECT}\?\.(\w+)",
    rf"{_REMOTE_OBJECT}\.(\w+)\s*(?:&&|;)",
    rf"&&\s*{_REMOTE_OBJECT}\.(\w+)",
)


def _methods(source: Path, cls: str) -> set[str]:
    """Read from source, since the remote window's module needs a webview to import."""
    (node,) = (
        n
        for n in ast.parse(source.read_text()).body
        if isinstance(n, ast.ClassDef) and n.name == cls
    )
    return {f.name for f in node.body if isinstance(f, ast.FunctionDef)}


def _names(pattern: str, pages: list[Path]) -> set[str]:
    return {name for page in pages for name in re.findall(pattern, page.read_text())}


def test_every_method_a_page_calls_on_the_remote_window_exists_or_is_checked_for():
    called = _names(rf"{_REMOTE_OBJECT}\??\.(\w+)\(", _ALL_PAGES)
    guarded = {name for guard in _GUARDS for name in _names(guard, _ALL_PAGES)}

    has = _methods(_SRC / "grove/window/macos/remote.py", "_GroveApi") | _methods(
        _SRC / "grove/window/links.py", "LinkApi"
    )
    missing = called - guarded - has

    assert not missing, f"pages call {sorted(missing)} unguarded on a remote window's object"


def test_every_method_the_local_window_pages_call_exists():
    called = _names(r"pywebview\.api\.(\w+)\(", _WINDOW_PAGES)

    assert {name for name in called if not hasattr(api.Api, name)} == set()
