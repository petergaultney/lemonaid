"""The text a terminal shows, read from a capture that keeps its escape sequences.

Harnesses draw placeholders and suggested prompts in faint text inside an empty
composer, so only a styled capture tells them apart from text someone typed.
"""

import re

_ESCAPE = re.compile(
    r"\x1b\[(?P<params>[0-9;:?<=>]*)[ -/]*(?P<final>[@-~])"  # CSI, SGR among them
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"  # OSC, such as an OSC 8 hyperlink
    r"|\x1b[@-Z\\-_]"
)
_COLOR_ARGS = {"5": 1, "2": 3}  # after 38/48/58: an indexed color, or r;g;b


def _faint_after(params: str, faint: bool) -> bool:
    codes = params.split(";")  # a colon-form 38:2::r:g:b stays one code, matching none
    i = 0
    while i < len(codes):
        code = codes[i]
        if code in ("", "0", "22"):
            faint = False
        elif code == "2":
            faint = True
        elif code in ("38", "48", "58") and i + 1 < len(codes):
            i += 1 + _COLOR_ARGS.get(codes[i + 1], 0)

        i += 1

    return faint


def visible(screen: str, keep_faint: bool = True) -> str:
    """*screen* without its escape sequences, and without its faint text unless *keep_faint*.
    Line breaks stay, so both views of a screen have the same lines."""
    shown = []
    faint = False
    at = 0
    for escape in _ESCAPE.finditer(screen):
        text = screen[at : escape.start()]
        shown.append(text if keep_faint or not faint else "\n" * text.count("\n"))
        if escape["final"] == "m":
            faint = _faint_after(escape["params"], faint)
        at = escape.end()

    text = screen[at:]
    shown.append(text if keep_faint or not faint else "\n" * text.count("\n"))
    return "".join(shown)
