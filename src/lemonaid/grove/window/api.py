"""The page's calls into Python, as `window.pywebview.api.<name>`."""

import dataclasses
import functools
from collections import abc
from typing import Any

from ... import grove_name
from ...config import Config
from ...front_end import pick
from ...front_end.tmux import adapter
from ...inbox import db
from ...log import get_logger
from ...remote_groves import opening
from ...remote_groves import page as remote_page
from ..tui.frame import Grove
from . import data, edits, home, jump, links, settings, steps, turns, usage

_log = get_logger("grove.window")


@dataclasses.dataclass
class Shared:
    """What the page's calls, the socket and the refresher share. Each field is replaced whole."""

    config: Config
    grove: Grove | None = None
    named: grove_name.GroveName = grove_name.UNNAMED  # as the last refresh read it
    client: str = ""  # the tmux client tty the window was last summoned over
    terminal: Any = None  # the app that was frontmost then, which gets the focus back
    displays: str = ""  # the displays connected when the window was last placed (`native.displays`)
    placed: list[float] | None = None  # the frame it was given then, to tell whether it was moved
    over: bool = True  # whether it is over the terminal (`placement.over_terminal`)
    placing: bool = False  # while the window places itself, its own moves aren't kept
    moves: int = 0  # move notices so far, so only the last of a drag's keeps where it ended
    screen_notices: int = 0  # the same for macOS's notices that the screens changed
    reload: abc.Callable[[], Grove] = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        self.reload = data.reloader(self.config)


class Api:
    """pywebview exposes an object's methods to the page; *hide* hides the window, *leave* goes back
    to the terminal, hiding the window only over it, *stick* puts the window back over the terminal,
    *drag* moves it with the pointer, *refresh* starts a reload of the grove without waiting for it,
    *home* shows this machine's grove again after another grove's pages, and *link* opens an
    address."""

    def __init__(
        self,
        shared: Shared,
        hide: abc.Callable[[], None],
        refresh: abc.Callable[[], None],
        leave: abc.Callable[[], None],
        stick: abc.Callable[[], None],
        drag: abc.Callable[[], None],
        home: abc.Callable[[], None],
        link: abc.Callable[[str], None] = links.open_link,
    ) -> None:
        self._shared, self._hide, self._refresh = shared, hide, refresh
        self._leave, self._stick, self._drag, self._home = leave, stick, drag, home
        self._link = link
        self._turns = turns.Turns()

    def data(self) -> dict | None:
        """The grove as the page draws it, with its own name and color, so a page shows one given
        elsewhere without loading again."""
        if not self._shared.grove:
            return None

        return data.shown(self._shared.grove) | grove_name.said(self._shared.named)

    def jump(self, channel: str) -> str:
        """Leaves for the terminal once the jump is made. A newer jump stops one still under way,
        which then neither switches nor leaves."""
        if opening.is_far(channel):
            url, problem = opening.page(channel)
            if url:
                self._link(url)
            return problem

        shared = self._shared
        known = shared.grove.rows.get(channel) if shared.grove else None
        acting = functools.partial(self._turns.acting, self._turns.take())
        with steps.timed(_log, f"jump to {channel}") as step:
            try:
                problem = jump.to(channel, shared.client, shared.config, known, acting, step)
                if not problem:
                    with acting():
                        self._leave()
                    step("window left")
            except turns.Superseded:
                return ""
        return problem

    def dismiss(self) -> None:
        self._hide()

    def to_terminal(self) -> None:
        self._leave()

    def drag(self) -> None:
        """Move the window with the pointer, from a press on the top bar, until it's let go."""
        self._drag()

    def stick(self) -> None:
        """Put the window back over the terminal, for this set of displays."""
        self._stick()

    def plant(self, digit: str, key: str, x: float, y: float) -> str:
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"

        problem = data.plant(grove, digit, key, float(x), float(y))
        if not problem:
            self._refresh()
        return problem

    def block_refusal(self, digit: str, sides: list[str], dx: int, dy: int) -> str:
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"
        return data.block_refusal(grove, digit, sides, int(dx), int(dy))

    def reframe(self, digit: str, sides: list[str], dx: int, dy: int) -> str:
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"

        problem = data.reframe(grove, digit, sides, int(dx), int(dy))
        if not problem:
            self._refresh()
        return problem

    def search(self, text: str) -> list[dict]:
        grove = self._shared.grove
        return data.search(grove, text) if grove else []

    def remote_search(self, text: str) -> list[dict]:
        return remote_page.search(str(text))

    def remote_grove(self, id: str) -> dict | None:
        return remote_page.grove(str(id))

    def remote_offers(self, id: str, seen: remote_page.Seen, kind: str) -> dict:
        return remote_page.offers(str(id), seen, str(kind))

    def remote_keep(self, id: str, seen: remote_page.Seen, kind: str, group: str) -> dict:
        """Show a lemon, tree or block of another grove here; what happened."""
        done = remote_page.keep(str(id), seen, str(kind), str(group))
        self._refresh()
        return done

    def edit_info(self, action: str, digit: str, key: str, channel: str) -> dict:
        grove = self._shared.grove
        if grove is None:
            return {"problem": "the grove is loading"}
        return edits.info(grove, self._shared.config, action, digit, key, channel)

    def edit(self, action: str, digit: str, key: str, channel: str, answer: str) -> str:
        """Make an edit; what happened, for the page's message line. The grove is reloaded
        either way, since an edit can change some lemons and refuse others."""
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"

        here = pick.around_caller()  # the window runs in a tmux session of its own
        rename = here.rename_workspace if here else None
        done = edits.make(grove, self._shared.config, action, digit, key, channel, answer, rename)
        self._refresh()
        return done

    def open_link(self, url: str) -> None:
        links.open_link(url)

    def open_page(self, url: str) -> str:
        """Open a lemon's page on a connected grove."""
        self._link(url)
        return ""

    def groves(self) -> list[dict]:
        """The grove the window shows itself, which has no address: the way back to it from
        another grove's pages (`stand/groves.js`)."""
        return [{"name": home.name(self._shared.named), "url": ""}]

    def named(self) -> dict:
        """This grove's name and color as the last refresh read them, for a page to repaint by."""
        return dataclasses.asdict(self._shared.named)

    def name_grove(self, name: str, color: str) -> str:
        """Gives this grove the name and color every view of it shows by default; "" once saved,
        else why not."""
        try:
            with db.connect() as conn:
                self._shared.named = grove_name.save(conn, str(name), str(color))
        except ValueError as error:
            return str(error)

        return ""

    def letters(self) -> dict:
        return settings.letters()

    def keep_letters(self, kept: dict) -> None:
        settings.update({"letters": kept})

    def show_grove(self, url: str) -> bool:
        if url:
            return False

        self._home()
        return True

    def look(self) -> dict:
        """What the config says about how the page looks."""
        tui = self._shared.config.tui
        return {
            "opacity": tui.grove_window_opacity,
            "crownsOnTop": tui.grove_window_crowns_on_top,
            "paths": tui.grove_window_paths,
            "flipKey": tui.grove_flip_key,
            "flipHold": tui.grove_flip == "hold",
            "usageKey": tui.keybindings.usage_view,
            "summonPrefix": adapter.summon_key_prefix(),
            "summoned": True,  # each summon opens on the whole grove
        }

    def usage_cached(self) -> dict | None:
        return usage.cached_view(self._shared.config)

    def usage(self) -> dict:
        return usage.view(self._shared.config)

    def stump_refusal(self, digit: str, key: str, dx: int, dy: int) -> str:
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"
        return data.stump_refusal(grove, digit, key, int(dx), int(dy))

    def stump_drop(self, digit: str, key: str, dx: int, dy: int) -> str:
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"

        problem = data.stump_drop(grove, digit, key, int(dx), int(dy))
        if not problem:
            self._refresh()
        return problem

    def zoom(self, grove: str) -> dict:
        return settings.zoom(grove)

    def keep_zoom(self, grove: str, kept: dict) -> None:
        settings.keep_zoom(grove, kept)

    def keep(self, kept: dict) -> None:
        settings.update(kept)

    def log(self, line: str) -> None:
        _log.info("page: %s", line)
