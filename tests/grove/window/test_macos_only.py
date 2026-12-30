"""Everything but the two native windows runs on Linux too, so only they may use macOS."""

import ast
from pathlib import Path

import lemonaid

_SRC = Path(lemonaid.__file__).parents[1]
_ALLOWED = (_SRC / "lemonaid/grove/window/macos", _SRC / "lemonaid_slack/window.py")
_FRAMEWORKS = {
    "AppKit",
    "CoreFoundation",
    "Foundation",
    "objc",
    "PyObjCTools",
    "Quartz",
    "Security",
    "WebKit",
    "webview",  # pywebview runs elsewhere, but the windows drawn with it reach into its macOS side
}


def _imported(source: Path) -> set[str]:
    """The top-level packages *source* imports, inside functions too."""
    nodes = list(ast.walk(ast.parse(source.read_text())))
    return {
        alias.name.split(".")[0] for n in nodes if isinstance(n, ast.Import) for alias in n.names
    } | {
        n.module.split(".")[0]
        for n in nodes
        if isinstance(n, ast.ImportFrom) and n.module and not n.level
    }


def test_only_the_native_windows_import_a_macos_framework():
    using = {f for f in _SRC.rglob("*.py") if _imported(f) & _FRAMEWORKS}
    elsewhere = {f for f in using if not any(f.is_relative_to(at) for at in _ALLOWED)}

    assert using, "found no macOS import at all, so this checked nothing"
    assert not elsewhere, f"move into grove/window/macos: {sorted(map(str, elsewhere))}"
