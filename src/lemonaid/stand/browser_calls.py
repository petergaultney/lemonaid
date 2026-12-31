"""The calls a browser's page makes into Python: the grove window's own (`window/api.py`), changed
where a browser on another machine can't do what the window does, and those of a lemon's page."""

import time
from collections import abc
from pathlib import Path

from .. import keys, threads
from ..bookmark import marks
from ..brief import attached, pr
from ..doc_plugins import configured
from ..grove.draw import bars
from ..grove.tui import frame
from ..grove.window import api, edits
from ..harness import askers
from ..inbox import db, pins
from ..remote_groves import opening
from ..remote_groves import page as remote_page
from . import (
    attachments,
    brief_comments,
    brief_page,
    commands,
    drafts,
    group_edit,
    lemon,
    models,
    note_ticks,
    pages,
    questions,
    stops,
    vault_comments,
    vault_notes,
)
from .push import calls as push_calls


def _brief(channel: str) -> Path | None:
    with db.connect() as conn:
        return attached.by_channel(conn, [channel]).get(channel)


class WebApi(api.Api):
    def __init__(
        self,
        shared: api.Shared,
        prs: pr.Lookup,
        served: dict[str, tuple[bytes, str]],
        **window: abc.Callable[[], None],
    ) -> None:
        """*prs* answers a PR's state without waiting; *served* is each page by its path, made
        again when the grove is renamed; *window* is the window `Api`'s callbacks."""
        super().__init__(shared, **window)
        self._prs = prs
        self._served = served

    def name_grove(self, name: str, color: str) -> str:
        problem = super().name_grove(name, color)
        if not problem:
            self._served.update(
                pages.served(
                    self._shared.config.stand,
                    pages.grove_of(self._shared.named),
                    keys.of_threads(self._shared.config.tui.keybindings),
                )
            )
        return problem

    def look(self) -> dict:
        return {
            **super().look(),
            "summoned": False,
            "summonPrefix": "",
        }  # a browser's page stays open, and has no tmux prefix

    def jump(self, channel: str) -> str | dict[str, str]:  # type: ignore[override]
        if marks.is_bookmark(channel):
            return (
                "A bookmark is a terminal on the computer; jump to it from the inbox or grove there"
            )

        if opening.is_far(channel):
            url, problem = opening.page(channel)
            return {"page": url} if url else problem

        with db.connect() as conn:
            found = db.get_by_channel(conn, channel, unread_only=False)
        return {"lemon": channel} if found else f"No live lemon on {channel}"

    def remote_visit(self, asked: str) -> dict:
        return opening.visit(str(asked))

    def remote_listed(self, text: str) -> list[dict]:
        return remote_page.listed(str(text))

    def attention(self) -> list[tuple[str, str, str, bool]]:
        """The grove's counts by status, as runs for `attention.js`; none before it first loads."""
        grove = self._shared.grove
        return bars.chips(frame.attention(grove)) if grove else []

    def switch(self, channel: str) -> str:
        """The window's jump, which switches the server's terminal."""
        return super().jump(channel)

    def lemon(self, channel: str, width: int = brief_page.WIDTH) -> dict:
        grove = self._shared.grove
        group = lemon.group_of(grove.blocks, channel) if grove else ("", "")
        shown = lemon.view(channel, self._shared.config, self._prs, int(width), group)
        if "error" in shown:
            return shown

        return {
            **shown,
            "notes": sorted(vault_notes.of_brief(channel, self._shared.config.brief.vaults)),
        }

    def vault_note(self, owner: str, channel: str, vault: str, file: str) -> dict:
        """A note the lemon's brief links to (`vault_notes`), read from disk now, with the name a
        comment on it is signed with."""
        plugins = configured.plugins()
        return {
            **vault_notes.read(channel, vault, file, self._shared.config.brief.vaults, plugins),
            "comments": bool(plugins),
            "author": owner,
        }

    def vault_comment(self, owner: str, channel: str, sent: dict) -> dict:
        if not isinstance(sent, dict):
            raise TypeError("a comment is an object")

        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        vaults = tuple(self._shared.config.brief.vaults)
        return vault_comments.add(channel, sent, vaults, configured.plugins(), owner, at)

    def vault_tick(self, owner: str, channel: str, sent: dict) -> dict:
        if not isinstance(sent, dict):
            raise TypeError("a tick is an object")

        return note_ticks.tick(channel, sent, self._shared.config.brief.vaults, owner)

    def brief_threads(self, owner: str, channel: str) -> dict:
        return brief_comments.read(
            channel, configured.plugins(), owner, tuple(self._shared.config.brief.vaults)
        )

    def brief_comment(self, owner: str, channel: str, sent: dict) -> dict:
        if not isinstance(sent, dict):
            raise TypeError("a comment is an object")

        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return brief_comments.add(
            channel,
            sent,
            configured.plugins(),
            owner,
            at,
            tuple(self._shared.config.brief.vaults),
        )

    def talk(self, channel: str) -> dict:
        return lemon.talk(channel)

    def commands(self, channel: str) -> dict:
        return commands.of(channel)

    def say(self, channel: str, text: str, attached: abc.Sequence[str] = ()) -> str:
        return lemon.say(channel, text, self._shared.config, attached)

    def switch_model(self, channel: str, name: str) -> dict:
        return models.switch(channel, str(name), self._shared.config)

    def draft(self, channel: str) -> str:
        return drafts.of(channel)

    def clear_draft(self, channel: str) -> str:
        return drafts.clear(channel)

    def stop(self, channel: str) -> str:
        return stops.stop(channel)

    def answer(self, channel: str, asked: str, answers: abc.Sequence[dict]) -> str:
        return questions.answer(channel, askers.of(channel), asked, answers)

    def start_thread(self, channel: str, said: str) -> str:
        """Start a thread in the lemon's brief; "" once it is sent, else why not."""
        path = _brief(channel)
        return threads.user.start(path, str(said)) if path else brief_comments.NO_BRIEF

    def reply_thread(self, channel: str, number: int, title: str, said: str) -> str:
        path = _brief(channel)
        if path is None:
            return brief_comments.NO_BRIEF
        return threads.user.reply(path, int(number), str(title), str(said))

    def fold_thread(self, channel: str, number: int, title: str, collapsed: bool) -> str:
        path = _brief(channel)
        if path is None:
            return brief_comments.NO_BRIEF
        return threads.user.fold(path, int(number), str(title), bool(collapsed))

    def delete_thread(self, channel: str, number: int, title: str) -> str:
        path = _brief(channel)
        if path is None:
            return brief_comments.NO_BRIEF
        return threads.user.delete(path, int(number), str(title))

    def lemon_read(self, channel: str, read: bool) -> str:
        return lemon.set_read(channel, bool(read))

    def page_seen(self, token: str, latest: str) -> str:
        return lemon.page_seen(str(token), str(latest))

    def attach(self, name: str, mime: str, content: str) -> dict | str:
        return attachments.save(name, mime, content)

    def detach(self, found_id: str) -> str:
        return attachments.drop(found_id)

    def push_key(self) -> dict:
        return push_calls.key()

    def push_device(self, endpoint: str) -> bool:
        return push_calls.device(endpoint)

    def push_subscribe(self, subscription: dict) -> str:
        return push_calls.subscribe(subscription)

    def push_unsubscribe(self, endpoint: str) -> str:
        return push_calls.unsubscribe(endpoint)

    def push_test(self, endpoint: str) -> str:
        return push_calls.test(endpoint)

    def read(self, channel: str, news: float) -> None:
        """Mark the lemon read, as opening its page does, unless it has reported since *news*,
        the report the page last drew (`talk`'s `news`)."""
        with db.connect() as conn:
            db.mark_read_through(conn, channel, news)

    def vaults(self) -> list[str]:
        return [root.name for root in self._shared.config.brief.vaults]

    def pins(self) -> list[str]:
        """The pinned lemons' channels, in the inbox's order."""
        with db.connect() as conn:
            at = pins.pinned_positions(conn)
        return sorted(at, key=at.__getitem__)

    def _placed(self, channel: str) -> tuple[str, str] | str:
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"
        return edits.placed(grove, channel) or "the grove doesn't show that lemon"

    def lemon_edit_info(self, action: str, channel: str) -> dict:
        """The window's `edit_info` for a page that knows only the lemon."""
        at = self._placed(channel)
        return {"problem": at} if isinstance(at, str) else self.edit_info(action, *at, channel)

    def lemon_edit(self, action: str, channel: str, answer: str) -> dict:
        """What happened, and whether the lemon is gone from the inbox now, as an archived one is:
        the edits answer a refusal and a change alike in words, and its page has nothing to show."""
        at = self._placed(channel)
        said = at if isinstance(at, str) else self.edit(action, *at, channel, answer)
        with db.connect() as conn:
            row = db.get_by_channel(conn, channel, unread_only=False)
        return {"said": said, "gone": row is None or row.is_archived}

    def group_edit_info(self, name: str) -> dict:
        return group_edit.info(name)

    def group_edit(self, action: str, name: str, answer: str) -> str:
        return group_edit.make(action, name, answer)


# What a browser may call, named one by one so a method added to the native window isn't served
# by accident. The window's own placing (dismiss, drag, stick, to_terminal) and open_link are the
# browser's to do (shim.js) and aren't here.
CALLS = frozenset(
    {
        "answer",
        "attach",
        "attention",
        "block_refusal",
        "brief_comment",
        "brief_threads",
        "clear_draft",
        "commands",
        "data",
        "delete_thread",
        "detach",
        "draft",
        "edit",
        "edit_info",
        "fold_thread",
        "group_edit",
        "group_edit_info",
        "jump",
        "lemon",
        "lemon_edit",
        "lemon_edit_info",
        "lemon_read",
        "log",
        "look",
        "name_grove",
        "named",
        "page_seen",
        "pins",
        "plant",
        "push_device",
        "push_key",
        "push_subscribe",
        "push_test",
        "push_unsubscribe",
        "read",
        "reframe",
        "remote_grove",
        "remote_keep",
        "remote_listed",
        "remote_offers",
        "remote_visit",
        "remote_search",
        "reply_thread",
        "say",
        "search",
        "start_thread",
        "stop",
        "stump_drop",
        "stump_refusal",
        "switch",
        "switch_model",
        "talk",
        "usage",
        "usage_cached",
        "vault_note",
        "vault_comment",
        "vault_tick",
        "vaults",
    }
)
AS_OWNER = frozenset(
    {"brief_threads", "brief_comment", "vault_note", "vault_comment", "vault_tick"}
)  # the server passes `_owner()` first
