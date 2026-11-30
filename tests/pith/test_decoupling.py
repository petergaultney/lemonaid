"""lemonaid and pith know each other only through lemonaid's commands and its document
plugin protocol."""

import re
from pathlib import Path

_SRC = Path(__file__).parents[2] / "src"


def test_pith_never_imports_lemonaid() -> None:
    for path in sorted((_SRC / "pith").rglob("*.py")):
        assert not re.search(r"^\s*(from|import) lemonaid", path.read_text(), re.M), path


def test_lemonaid_never_imports_pith() -> None:
    for path in sorted((_SRC / "lemonaid").rglob("*.py")):
        assert not re.search(r"^\s*(from|import) pith\b", path.read_text(), re.M), path
