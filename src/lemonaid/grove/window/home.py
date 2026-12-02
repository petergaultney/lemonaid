"""The local grove window's own page, with the grove switcher a served grove's pages have
(`stand/groves.js`), and the way back to it from another grove's pages.

The page comes from a string, so it has no address another grove could open, and its storage
doesn't outlive a run: its list of groves is kept with the window's settings instead.
"""

import base64
from importlib import resources

from ... import grove_name
from . import page, settings

_KEPT = "groves"  # the page's list of groves, as the text groves.js keeps
# How long a window waits to replace its page after a call from that page asked for it: pywebview
# answers the call into the page, and fails noisily if the page has gone.
ANSWERED_SECONDS = 0.2


def name(grove: grove_name.GroveName) -> str:
    return grove.name or grove_name.host()


def html(kept: str, grove: grove_name.GroveName) -> str:
    stand = resources.files("lemonaid").joinpath("stand")
    icon = base64.b64encode(stand.joinpath("icon.svg").read_bytes()).decode()
    switcher = (
        f"window.groveName = {page.script_json(grove.name)};\n"
        f"window.groveColor = {page.script_json(grove.color)};\n"
        f"window.groveHost = {page.script_json(grove_name.host())};\n"
        'window.groveSelf = "";\n'
        f"window.groveStore = (() => {{ let kept = {page.script_json(kept or None)};\n"
        f"  return {{get: () => kept, set: text => {{ kept = text; window.pywebview.api.keep({{{_KEPT}: text}}); }}}};\n"
        "})();\n"
        f"{stand.joinpath('groves.js').read_text()}"
    )
    shown = page.html().replace('src="icon.svg"', f'src="data:image/svg+xml;base64,{icon}"', 1)
    at = shown.index("<script")
    return f"{shown[:at]}<script>\n{switcher}</script>\n{shown[at:]}"


def load() -> str:
    kept = settings.load().get(_KEPT, "")
    return html(kept if isinstance(kept, str) else "", grove_name.current())
