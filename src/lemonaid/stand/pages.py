"""The pages `stand serve` sends, each with the scripts it needs run before its own.

The grove page is the window's canvas, made for a pointer and a keyboard. A phone is sent to the
list of groups in its place, which opens a lemon's page as the canvas does.
"""

import dataclasses
import json
from collections import abc
from importlib import resources

from .. import grove_name, stand_config
from ..grove.window import page
from ..pages import comments
from . import icons

_ICONS = {
    "apple-touch-icon.png": "image/png",
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
    "icon-maskable.png": "image/png",  # Android's: fills the shape it crops an icon to
}
_FILES = {
    "badge.png": "image/png",  # a notification's small icon: Android draws only its shape, in white
    "sw.js": "text/javascript",  # the service worker: push notifications, and the pages kept offline
}
_COMMENTS = (
    "comments.js",
    "pass_prefix.js",
    "penciled.js",
)  # the pages' comment panel, which the vault reader starts on a note
_MANIFEST = "manifest.webmanifest"  # what a phone installs the grove as
_NO_KEYS: abc.Mapping[str, str] = {}
_THEME = "#0b0e13"  # the bar a phone draws above the page, unless the grove has its own color


@dataclasses.dataclass(frozen=True)
class Grove:
    """What tells this grove from another: the name an installed app and the pages show, and the
    color of its icons and the phone's bar, or "" for the lemon's own yellow."""

    name: str = "lemonaid"
    color: str = ""


def grove_of(named: grove_name.GroveName) -> Grove:
    return Grove(named.name or Grove.name, named.color)


def _links(grove: Grove) -> str:
    return (
        '<link rel="icon" href="icon.svg" type="image/svg+xml">'
        '<link rel="apple-touch-icon" href="apple-touch-icon.png">'
        '<link rel="manifest" href="manifest.webmanifest">'
        f'<meta name="theme-color" content="{grove.color or _THEME}">'
    )


def _first(scripts: str, into: str, grove: Grove) -> str:
    """*into* with *scripts* run before its own, and the grove's icons and manifest."""
    into = into.replace("</head>", f"{_links(grove)}</head>", 1)
    at = into.index("<script")
    return f"{into[:at]}<script>\n{scripts}</script>\n{into[at:]}"


def _page_keys(keys: stand_config.StandConfig) -> dict[str, str]:
    """The `[stand]` keys, without its lemon pages' CDNs, which only the server uses."""
    return {k: getattr(keys, k) for k in ("prefix", "home", "literal", "brief")}


def _keys(keys: stand_config.StandConfig, grove: Grove) -> str:
    """The scripts every page runs before its own. A grove left with the default name goes by its
    host in the switcher, since two such groves would otherwise look alike."""
    here = resources.files(__package__)
    return (
        f"{here.joinpath('notes.js').read_text()}\n"
        f"{here.joinpath('vaults.js').read_text()}\n"
        f"{here.joinpath('links.js').read_text()}\n"
        f"{here.joinpath('header_drag.js').read_text()}\n"
        f"window.groveName = {page.script_json('' if grove.name == Grove.name else grove.name)};\n"
        f"window.groveColor = {page.script_json(grove.color)};\n"
        f"{here.joinpath('groves.js').read_text()}\n"
        f"{here.joinpath('visit.js').read_text()}\n"
        f"window.groveKeys = {page.script_json(_page_keys(keys))};\n"
        f"{here.joinpath('prefix.js').read_text()}"
    )


def canvas(keys: stand_config.StandConfig, grove: Grove) -> str:
    """The window's page, with the shim that turns its Python calls into requests first."""
    shim = resources.files(__package__).joinpath("shim.js").read_text()
    return _first(f"{shim}\n{_keys(keys, grove)}", page.html(), grove)


def _phone(
    keys: stand_config.StandConfig,
    grove: Grove,
    name: str,
    own: tuple[str, ...] = (),
    window_own: tuple[str, ...] = (),
) -> str:
    """A page made for a phone, which edits a lemon in a sheet of its own (`edit.js`) and keeps
    conversations to draw at once (`talks.js`), and runs its *own* scripts, after the grove window's
    *window_own* ones it shares, before its body's. The
    phone pages' shared look (`phone.css`) comes before the page's own styles, which refine it,
    and a wide screen's bars (`desktop.css`) after them, which override them."""
    here = resources.files(__package__)
    scripts = "\n".join(
        [
            *(page.static_text(each) for each in ("attention.js", "statuses.js", *window_own)),
            *(
                here.joinpath(each).read_text()
                for each in ("edit.js", "talks.js", "header_attention.js", *own)
            ),
        ]
    )
    body = (
        here.joinpath(name)
        .read_text()
        .replace(
            "<style>", f"<style>\n{here.joinpath('phone.css').read_text()}</style>\n<style>", 1
        )
        .replace(
            "</head>", f"<style>\n{here.joinpath('desktop.css').read_text()}</style></head>", 1
        )
    )
    return _first(f"{_keys(keys, grove)}\n{scripts}", body, grove)


def lemon(
    keys: stand_config.StandConfig, grove: Grove, thread_keys: abc.Mapping[str, str] = _NO_KEYS
) -> str:
    """A lemon's page, whose brief takes *thread_keys*, by action, as a terminal brief view does."""
    body = _phone(
        keys,
        grove,
        "lemon.html",
        (
            "attach.js",
            "sent.js",
            "sent_files.js",
            "landmarks.js",
            "readnews.js",
            "slash.js",
            "page_menu.js",
            "lemon_pages.js",
            "thread_ids.js",
            "brief_comments.js",
            "user_threads.js",
            "brief_keys.js",
            "note_places.js",
            "code_colors.js",
            "sideways.js",
            "vault_comments.js",
            "vault_reader.js",
            "question.js",
            "status_line.js",
            "up.js",
        ),
    )
    at = body.index("<script")
    given = f"<script>window.groveThreadKeys = {page.script_json(dict(thread_keys))};</script>\n"
    return f"{body[:at]}{given}{body[at:]}"


def groups(keys: stand_config.StandConfig, grove: Grove) -> str:
    return _phone(keys, grove, "groups.html", ("bar.js", "find.js", "find_history.js", "swipe.js"))


def elsewhere(keys: stand_config.StandConfig, grove: Grove) -> str:
    """Where a lemon of another grove is opened from a link here."""
    return _phone(keys, grove, "elsewhere.html")


def vaults(keys: stand_config.StandConfig, grove: Grove) -> str:
    return _phone(keys, grove, "vaults.html")


def settings(keys: stand_config.StandConfig, grove: Grove) -> str:
    return _phone(keys, grove, "settings.html", ("bar.js", "usage.js"), ("usage_chart.js",))


def _manifest(grove: Grove) -> bytes:
    shown = json.loads(resources.files(__package__).joinpath(_MANIFEST).read_text())
    colored = {"theme_color": grove.color} if grove.color else {}
    return json.dumps(
        {**shown, "name": grove.name, "short_name": grove.name, **colored}, indent=2
    ).encode()


def _icons(grove: Grove) -> dict[str, tuple[bytes, str]]:
    here = resources.files(__package__)
    if not grove.color:
        return {
            name: (here.joinpath(name).read_bytes(), kind)
            for name, kind in {"icon.svg": "image/svg+xml", **_ICONS}.items()
        }

    color = icons.hex_rgb(grove.color)
    return {
        "icon.svg": (
            icons.svg(here.joinpath("icon.svg").read_text(), color).encode(),
            "image/svg+xml",
        ),
        **{
            name: (icons.png(here.joinpath(name).read_bytes(), color), kind)
            for name, kind in _ICONS.items()
        },
    }


def served(
    keys: stand_config.StandConfig, grove: Grove, thread_keys: abc.Mapping[str, str] = _NO_KEYS
) -> dict[str, tuple[bytes, str]]:
    """Each page, icon and the manifest by its path, with its content type."""
    here, html = resources.files(__package__), "text/html; charset=utf-8"
    return {
        "grove": (canvas(keys, grove).encode(), html),
        "lemon": (lemon(keys, grove, thread_keys).encode(), html),
        "groups": (groups(keys, grove).encode(), html),
        "vaults": (vaults(keys, grove).encode(), html),
        "elsewhere": (elsewhere(keys, grove).encode(), html),
        "settings": (settings(keys, grove).encode(), html),
        "pair": (
            here.joinpath("pair.html").read_bytes(),
            html,
        ),  # alone: the grove scripts call what pairing guards
        **_icons(grove),
        **{name: (here.joinpath(name).read_bytes(), kind) for name, kind in _FILES.items()},
        **{
            name: (resources.files(comments).joinpath(name).read_bytes(), "text/javascript")
            for name in _COMMENTS
        },
        _MANIFEST: (_manifest(grove), "application/manifest+json"),
    }


def for_phone(user_agent: str) -> bool:
    """Phones name themselves "Mobile" in their user agent, and tablets mostly don't: a tablet's
    screen fits the grove."""
    return "Mobile" in user_agent
