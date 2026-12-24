"""The scratch pane's scrollable brief view, drawn as the lemon's card opened up."""

import ast
import dataclasses
import functools
import re
import subprocess
import sys
import time
import urllib.parse
from collections import abc
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token
from rich.text import Text
from textual import on
from textual.binding import Binding, BindingsMap
from textual.content import Content, Span
from textual.geometry import Size
from textual.style import Style
from textual.widgets import Collapsible, Markdown, Rule, Static
from textual.widgets._markdown import (  # no public name
    MarkdownBlock,
    MarkdownTable,
)

from .... import threads
from ....brief import attached, family, identity, links, pr, questions, render, target
from ....config import KeybindingsConfig, PlaceRoot
from ....log import get_logger
from ... import db, turns
from .. import scroll_position, utils
from . import brief_detail, brief_pages, brief_questions, brief_tables, brief_threads

_log = get_logger("tui.brief_view")
_OPENER = ["open"] if sys.platform == "darwin" else ["xdg-open"]

_DEFAULT_KEYS = KeybindingsConfig()
_CLICK_LINK = re.compile(r"link\((?P<href>'[^']*'|\"[^\"]*\")\)")


def _href(style: Style) -> str:
    """The URL of a Markdown link's `@click` action, or ""."""
    match = _CLICK_LINK.fullmatch(str(style.meta.get("@click", "")))
    return ast.literal_eval(match["href"]) if match else ""


def _drawn(section: render.Section, mid_turn: bool, held_mid_turn: bool) -> render.Section:
    """*section* in the state its lemon shows: `active` or `idle` without a status of its own.

    With *held_mid_turn*, a set status shows `active` mid-turn, kept as `held`.
    """
    if section.path is None:
        return section

    if not section.state:
        return dataclasses.replace(section, state="active" if mid_turn else "idle")

    state = turns.shown(section.state) if mid_turn and held_mid_turn else section.state
    return (
        section
        if state == section.state
        else dataclasses.replace(section, state=state, held=section.state)
    )


def _turns(shown: render.View, now: float, held_mid_turn: bool) -> render.View:
    """*shown* with each section in the state its lemon shows."""
    with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
        rows = db.get_active(conn)
        working = turns.briefs(rows, attached.by_channel(conn, (n.channel for n in rows)), now)

    return dataclasses.replace(
        shown,
        sections=tuple(
            _drawn(section, section.path in working, held_mid_turn) for section in shown.sections
        ),
    )


class _Card(Static):
    """A section's card header, laid out for whatever width the pane has."""

    DEFAULT_CSS = """
    _Card {
        height: auto;
        margin: 1 0;
    }
    """

    def __init__(
        self,
        section: render.Section,
        in_session: bool,
        now: float,
        unread: bool,
        neutral_timing: bool,
    ) -> None:
        super().__init__()
        self._section = section
        self._in_session = in_session
        self.now = now
        self.unread = unread
        self.neutral_timing = neutral_timing

    @property
    def path(self) -> Path | None:
        return self._section.path

    def _header(self, width: int) -> Text:
        return brief_detail.header(
            self._section,
            self._in_session,
            self.now,
            width,
            self.unread,
            self.neutral_timing,
        )

    def render(self) -> Text:
        return self._header(self.size.width)

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        return len(self._header(width).wrap(self.app.console, width)) if width else 0


def open_link(url: str) -> None:
    """Hand *url* to the system opener, which knows which app owns its scheme.

    Textual's default goes through `webbrowser`, which gives an `obsidian://`
    link to the browser instead of Obsidian.
    """
    try:
        subprocess.Popen([*_OPENER, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        _log.warning("could not open %s with %s: %s", url, _OPENER[0], e)


def _linked(content: Content) -> Content:
    """*content* with each link a terminal hyperlink too, clicked with its URL quoted once more.

    Textual makes a link clickable inside the app only. A hyperlink lets the
    terminal open it on cmd-click, from any line a wrapped label lands on.
    Textual's click message unquotes the URL, which breaks an encoded
    `obsidian://` file path, so the click action carries it quoted.
    """
    return Content(
        content.plain,
        spans=[
            Span(
                span.start,
                span.end,
                span.style
                + Style(link=href)
                + Style.from_meta({"@click": f"link({urllib.parse.quote(href, safe='')!r})"}),
            )
            if isinstance(span.style, Style) and (href := _href(span.style))
            else span
            for span in content.spans
        ],
    )


@functools.cache
def _linked_block(block: type[MarkdownBlock]) -> type[MarkdownBlock]:
    """*block* with its links made by `_linked`; a direct subclass, so its CSS is unchanged."""

    def _token_to_content(self: MarkdownBlock, token: Token) -> Content:
        return _linked(block._token_to_content(self, token))

    return type(block.__name__, (block,), {"_token_to_content": _token_to_content})


class _BriefTable(_linked_block(MarkdownTable)):
    def compose(self):
        headers, rows = self._get_headers_and_rows()
        self._headers, self._rows = headers, rows
        yield brief_tables.content(headers, rows)


class _BriefParser(MarkdownIt):
    def __init__(self) -> None:
        super().__init__("gfm-like")

    def validateLink(self, url: str) -> bool:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme.lower() == "file":
            return parsed.netloc in {"", "localhost"} and parsed.path.startswith("/")
        return super().validateLink(url)


class _Markdown(Markdown):
    """Markdown whose links open in their own app, from any block: a heading, paragraph or table cell."""

    def __init__(self, markdown: str | None = None, **kwargs) -> None:
        kwargs.setdefault("parser_factory", _BriefParser)
        super().__init__(markdown, **kwargs)

    def get_block_class(self, block_name: str) -> type[MarkdownBlock]:
        return (
            _BriefTable
            if block_name == "table_open"
            else _linked_block(super().get_block_class(block_name))
        )

    def on_markdown_link_clicked(self, event: Markdown.LinkClicked) -> None:
        event.prevent_default()
        open_link(event.href)


class _SessionBar(Static):
    DEFAULT_CSS = """
    _SessionBar {
        height: 1;
        margin-bottom: 1;
        content-align: center middle;
        background: $primary-darken-2;  /* yellow is a status's, and this is a session's name */
        color: $text;
        text-style: bold;
    }
    """

    def __init__(self, header: str) -> None:
        super().__init__(header.removeprefix("# ").strip(), markup=False)


class BriefView(scroll_position.StableScroll):
    DEFAULT_CSS = f"""
    BriefView {{
        height: 1fr;
        padding: 0 1;
    }}
    BriefView Markdown {{
        margin: 0;
        padding: 0;
    }}
    BriefView MarkdownBlock {{
        link-color: {utils.LINK_COLOR};
        link-style: underline;
        link-color-hover: {utils.LINK_COLOR};
        link-style-hover: bold underline;
    }}
    BriefView MarkdownBlockQuote {{
        border-left: outer {utils.ATTENTION_COLOR};
        color: {utils.ATTENTION_COLOR};
        margin: 0 0 1 0;
    }}
    /* Darker text on a light theme. :light also outranks Markdown's own light
       rule for the quote. Before the mid-turn rule, which has the same
       specificity and must still win. */
    BriefView MarkdownBlock:light {{
        link-color: {utils.LINK_COLOR_LIGHT};
        link-color-hover: {utils.LINK_COLOR_LIGHT};
    }}
    BriefView MarkdownBlockQuote:light {{
        border-left: outer {utils.ATTENTION_TEXT_LIGHT};
        color: {utils.ATTENTION_TEXT_LIGHT};
    }}
    BriefView .brief-needs-mid-turn MarkdownBlockQuote {{
        border-left: outer $foreground 30%;
        color: $text-muted;
    }}
    BriefView .brief-terminal-notice {{
        height: auto;
        color: $warning;
        margin-bottom: 1;
    }}
    BriefView .brief-summary {{
        padding: 0;
        border-top: none;
    }}
    BriefView Rule {{
        color: $foreground 30%;
        margin: 0;
    }}
    BriefView .brief-children {{
        margin-bottom: 1;
    }}
    BriefView .brief-threads {{
        text-style: bold;
        color: $accent;
    }}
    BriefView .brief-unanswered {{
        color: $text-muted;
        text-style: italic;
    }}
    BriefView .brief-files {{
        color: $text-muted;
    }}
    BriefView .brief-question-keys {{
        dock: bottom;
        height: 1;
        color: $text-muted;
        background: $panel;
    }}
    """

    def __init__(
        self,
        pr_state: pr.Lookup = pr.no_state,
        vaults: abc.Collection[Path] = (),
        keys: KeybindingsConfig = _DEFAULT_KEYS,
        mid_turn_working: bool = False,
        roots: abc.Sequence[PlaceRoot] = (),
        neutral_timing: bool = False,
        summary: render.SummaryPolicy = render.DEFAULT_SUMMARY,
        **kwargs: object,
    ) -> None:
        super().__init__(**kwargs)
        self._summary = summary
        self._mid_turn_working = mid_turn_working
        self._neutral_timing = neutral_timing
        self._roots = roots
        self._rendered_markdown: str | None = None
        self._pr_states = pr.Cache(pr_state)
        self._vaults = vaults
        self._lemons: frozenset[str] = frozenset()
        self._keys = keys
        self._sections: tuple[render.Section, ...] = ()
        self._selected: brief_questions.Choice | None = None
        self._needs: dict[Path, _Markdown] = {}
        self._notice = ""
        self._answer: brief_threads.Place | None = None  # the thread `next_thread` last went to
        # Built as a map, not bound one by one, so a character such as `(` becomes its key name.
        self._bindings = BindingsMap.merge(
            [
                self._bindings,
                BindingsMap(
                    Binding(key, action, description, show=False)
                    for key, action, description in (
                        (keys.question_previous, "question(-1)", "Previous question"),
                        (keys.question_next, "question(1)", "Next question"),
                        (keys.answer, "answer", "Answer"),
                        (keys.answer_yes, "answer_yes", "Yes, approved"),
                        (keys.more_detail, "more_detail", "More detail"),
                        (keys.new_thread, "new_thread", "Start a thread"),
                        (keys.next_thread, "next_thread", "Next thread"),
                        (keys.reply_thread, "reply_thread", "Reply in it"),
                        (keys.fold_thread, "fold_thread", "Collapse it"),
                        (keys.delete_thread, "delete_thread", "Delete it"),
                    )
                    if key
                ),
            ]
        )

    def show(self, found: target.Target, unread: bool = False) -> None:
        self._notice = ""
        self._rendered_markdown = None
        self._selected = None
        self._answer = None
        self.update_brief(found, unread)
        self.scroll_home(animate=False)

    def notice(self, message: str) -> None:
        self._notice = message
        self.call_later(scroll_position.notice, self, message)

    def _widgets(
        self, shown: render.View, now: float, unread: bool
    ) -> list[Static | Markdown | Rule]:
        notice = (
            [Static(self._notice, classes="brief-terminal-notice", markup=False)]
            if self._notice
            else []
        )
        if not shown.sections:
            return [
                *notice,
                _Markdown(
                    links.linkify(render.to_markdown(shown, now), self._vaults, self._lemons)
                ),
            ]

        top: list[Static | Markdown | Rule] = (
            [_SessionBar(shown.header)]
            if shown.header.startswith("# ")
            else [_Markdown(shown.header)]
            if shown.header
            else []
        )
        sections = [
            widget
            for i, section in enumerate(shown.sections)
            for widget in (
                *([Rule()] if i else []),
                _Card(section, shown.in_session, now, unread, self._neutral_timing),
                *self._pages_widget(section),
                *(
                    [
                        Collapsible(
                            _Markdown(links.linkify(section.summary, self._vaults)),
                            title=render.summary_title(section),
                            collapsed=not section.summary_open,
                            classes="brief-summary",
                        )
                    ]
                    if section.summary
                    else []
                ),
                *(
                    [self._needs_widget(section)]
                    if section.needs_text or section.unmatched_questions
                    else []
                ),
                *(
                    [_Markdown(links.linkify(section.body, self._vaults, self._lemons))]
                    if section.body
                    else []
                ),
                *(
                    [Static(brief_detail.children(section), classes="brief-children")]
                    if section.children
                    else []
                ),
                *(
                    [
                        Static(threads.reading.HEADING, classes="brief-threads"),
                        *(self._entry_widget(section.path, entry) for entry in section.asked),
                    ]
                    if section.asked and section.path
                    else []
                ),
                *(
                    [_Markdown(links.linkify(section.tail, self._vaults, self._lemons))]
                    if section.tail
                    else []
                ),
            )
        ]
        return [
            *notice,
            *top,
            *sections,
            Rule(),
            Static(brief_detail.files(shown), classes="brief-files"),
            *([Static(hint, classes="brief-question-keys")] if (hint := self._hint()) else []),
        ]

    def _hint(self) -> str:
        return " \u00b7 ".join(
            part
            for part in (
                brief_questions.hint(self._keys) if self._selected and not self._answer else "",
                brief_threads.hint(self._keys, brief_threads.places(self._sections), self._answer)
                if self._askable()
                else "",
            )
            if part
        )

    def _entry_widget(self, path: Path, entry: threads.record.Entry) -> brief_threads.Entry:
        widget = brief_threads.Entry(
            path,
            entry,
            [
                _Markdown(links.linkify(turn.text, self._vaults, self._lemons))
                for turn in entry.turns
            ],
        )
        widget.set_class(widget.place == self._answer, "current")
        return widget

    def _needs_markdown(self, section: render.Section) -> str:
        selected = self._selected[1] if self._selected and self._selected[0] == section.path else ""
        return links.linkify(render.needs(section, True, selected), self._vaults, self._lemons)

    def _pages_widget(self, section: render.Section) -> list[_Markdown]:
        pages = brief_pages.markdown(section)
        return [_Markdown(pages)] if pages else []

    def _needs_widget(self, section: render.Section) -> _Markdown:
        widget = _Markdown(
            self._needs_markdown(section), classes="brief-needs-mid-turn" if section.held else ""
        )
        if section.path:
            self._needs[section.path] = widget
        return widget

    def _choices(self) -> list[brief_questions.Choice]:
        return brief_questions.choices(self._sections)

    def _section(self, path: Path) -> render.Section | None:
        return next((s for s in self._sections if s.path == path), None)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action in {"question", "answer", "answer_yes", "more_detail"}:
            return self._selected is not None
        if action == "new_thread":
            return bool(self._askable())
        if action == "next_thread":
            return bool(brief_threads.places(self._sections))
        if action in {"reply_thread", "fold_thread", "delete_thread"}:
            return self._answer in brief_threads.places(self._sections)

        return True

    def action_question(self, by: int) -> None:
        before = self._selected
        self._selected = brief_questions.step(self._choices(), self._selected, by)
        for path in {choice[0] for choice in (before, self._selected) if choice}:
            if (widget := self._needs.get(path)) and (section := self._section(path)):
                widget.update(self._needs_markdown(section))

    def single_brief(self) -> tuple[Path, str] | None:
        """The one brief this view shows, with its lemon's name; None when it shows none or several."""
        paths = [section.path for section in self._sections if section.path is not None]
        return (paths[0], self._lemon_name(paths[0])) if len(paths) == 1 else None

    def _lemon_name(self, path: Path) -> str:
        section = self._section(path)
        return (section.lemon.name if section and section.lemon else "") or path.stem

    def _send(self, choice: brief_questions.Choice, body: str) -> None:
        if why := brief_questions.send(choice[0], body):
            self.notify(why, title="Not sent", severity="error")
            return

        self.notify(f"Sent to {self._lemon_name(choice[0])}: {choice[1]}")

    def _answered(self, choice: brief_questions.Choice, text: str) -> None:
        """Send an answer to the lemon, or put it in the thread that asks."""
        path, label = choice
        section = self._section(path)
        bullet = (
            next((i.text for i in section.questions if i.label == label), "") if section else ""
        )
        if section and (asking := threads.record.asking(section.asked, bullet)):
            self._reply(path, asking, text)
        else:
            self._send(choice, brief_questions.answer(path, label, text))

    def _reply(self, path: Path, entry: threads.record.Entry, text: str) -> None:
        if why := threads.user.reply(path, entry.number, entry.title, text):
            self.notify(why, title="Not sent", severity="error")
            return

        self.notify(f"Replied to {self._lemon_name(path)} in {threads.record.label(entry.number)}")

    def action_answer(self) -> None:
        choice = self._selected
        if choice is None:
            return

        def answered(text: str | None) -> None:
            if text:
                self._answered(choice, text)

        self.app.push_screen(
            brief_questions.AnswerScreen(
                f"Answer {self._lemon_name(choice[0])}: {choice[1]}", "Your answer"
            ),
            answered,
        )

    def action_answer_yes(self) -> None:
        if self._selected:
            self._answered(self._selected, "Yes, approved")

    def action_more_detail(self) -> None:
        if self._selected:
            self._send(self._selected, questions.more_detail(self._selected[1]))

    def _askable(self) -> list[Path]:
        return [section.path for section in self._sections if section.path and section.lemon_id]

    def _in_view(self) -> Path | None:
        """The brief being read: the last whose card is at or above the top of the view."""
        askable = self._askable()
        above = [
            card.path
            for card in self.query(_Card)
            if card.path in askable and card.virtual_region.y <= self.scroll_offset.y + 1
        ]
        return above[-1] if above else next(iter(askable), None)

    def action_new_thread(self) -> None:
        path = self._in_view()
        if path is None:
            return

        name = self._lemon_name(path)

        def typed(text: str | None) -> None:
            if not text:
                return

            if why := threads.user.start(path, text):
                self.notify(why, title="Thread not started", severity="error")
                return

            self.notify(
                f"Asked {name}; the answer will be in this brief's {threads.reading.HEADING}"
            )

        self.app.push_screen(brief_questions.AnswerScreen(f"Ask {name}", "Your question"), typed)

    def _go_to(self, place: brief_threads.Place | None) -> None:
        self._answer = place
        for entry in self.query(brief_threads.Entry):
            entry.set_class(entry.place == place, "current")
        for bar in self.query(".brief-question-keys").results(Static):
            bar.update(self._hint())

    def _current(self) -> brief_threads.Entry | None:
        return next((e for e in self.query(brief_threads.Entry) if e.place == self._answer), None)

    def action_next_thread(self) -> None:
        self._go_to(brief_threads.following(brief_threads.places(self._sections), self._answer))
        if entry := self._current():
            self.scroll_to_widget(entry, top=True, animate=False)

    def action_reply_thread(self) -> None:
        current = self._current()
        if current is None:
            return

        path, entry = current.place[0], current.entry

        def typed(text: str | None) -> None:
            if text:
                self._reply(path, entry, text)

        self.app.push_screen(
            brief_questions.AnswerScreen(
                f"Reply in {threads.record.label(entry.number)}: {entry.title}", "Your reply"
            ),
            typed,
        )

    def action_fold_thread(self) -> None:
        if entry := self._current():
            entry.collapsed = not entry.collapsed

    @on(Collapsible.Toggled)
    def _toggled(self, event: Collapsible.Toggled) -> None:
        """Keep in the brief what a key or a click did to an answer."""
        entry = event.collapsible
        if not isinstance(entry, brief_threads.Entry) or entry.collapsed == entry.kept_collapsed:
            return

        entry.kept_collapsed = entry.collapsed
        self._go_to(entry.place)
        path, number = entry.place
        if why := threads.user.fold(path, number, entry.entry.title, entry.collapsed):
            self.notify(why, title="Not kept", severity="error")

    def action_delete_thread(self) -> None:
        entry = self._current()
        if entry is None:
            return

        path, number = entry.place

        def confirmed(yes: bool | None) -> None:
            if not yes:
                return

            if why := threads.user.delete(path, number, entry.entry.title):
                self.notify(why, title="Not deleted", severity="error")

        self.app.push_screen(brief_threads.DeleteScreen(entry.entry), confirmed)

    def update_brief(self, found: target.Target, unread: bool = False) -> None:
        """Redraw *found*, whose inbox row is *unread* or not."""
        now = time.time()
        shown = family.added(
            render.view(found, now, self._pr_states.get, self._roots, self._vaults, self._summary)
        )
        shown = _turns(shown, now, self._mid_turn_working)
        with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
            self._lemons = identity.known(conn)

        # A collapsed summary leaves only its title in the Markdown, so its text is part of what changed;
        # so are the pages, which live outside the brief.
        rendered = "\0".join(
            [
                render.to_markdown(shown, now, expanded=True),
                *(s.summary for s in shown.sections),
                *(brief_pages.markdown(s) for s in shown.sections),
            ]
        )
        if rendered == self._rendered_markdown:
            for card in self.query(_Card):
                card.now = now
                card.unread = unread
                card.refresh()
            return

        preserve = self._rendered_markdown is not None
        self._rendered_markdown = rendered
        self._sections = shown.sections
        available = self._choices()
        self._selected = (
            self._selected if self._selected in available else next(iter(available), None)
        )
        self._needs = {}
        self.call_later(scroll_position.replace, self, self._widgets(shown, now, unread), preserve)
