"""The local grove window's own page, with the grove switcher a served grove's pages have
(`stand/groves.js`), and the way back to it from another grove's pages.

The page comes from a string, so it has no address another grove could open, and its storage
doesn't outlive a run: its list of groves is kept with the window's settings instead.
"""

import base64
import json
import socket
from importlib import resources

from . import page, settings

_KEPT = "groves"  # the page's list of groves, as the text groves.js keeps
# How long a window waits to replace its page after a call from that page asked for it: pywebview
# answers the call into the page, and fails noisily if the page has gone.
ANSWERED_SECONDS = 0.2


def _script_json(value: object) -> str:
    """*value* as JSON that can't end the inline script it sits in."""
    return json.dumps(value).replace("<", "\\u003c")


def name() -> str:
    return socket.gethostname().split(".")[0] or "this machine"


def html(kept: str) -> str:
    stand = resources.files("lemonaid").joinpath("stand")
    icon = base64.b64encode(stand.joinpath("icon.svg").read_bytes()).decode()
    switcher = (
        f"window.groveName = {_script_json(name())};\n"
        'window.groveSelf = "";\n'
        f"window.groveStore = (() => {{ let kept = {_script_json(kept or None)};\n"
        f"  return {{get: () => kept, set: text => {{ kept = text; window.pywebview.api.keep({{{_KEPT}: text}}); }}}};\n"
        "})();\n"
        f"{stand.joinpath('groves.js').read_text()}"
    )
    shown = page.html().replace('src="icon.svg"', f'src="data:image/svg+xml;base64,{icon}"', 1)
    at = shown.index("<script")
    return f"{shown[:at]}<script>\n{switcher}</script>\n{shown[at:]}"


def load() -> str:
    kept = settings.load().get(_KEPT, "")
    return html(kept if isinstance(kept, str) else "")
