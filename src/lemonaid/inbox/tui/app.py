"""Main Lemonaid TUI application."""

import dataclasses
import os
import time
import typing as ty
from collections import abc
from pathlib import Path

from textual import events
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.css.query import NoMatches
from textual.screen import ModalScreen
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import ContentSwitcher, DataTable, Footer, Input, Static
from textual.widgets.data_table import RowKey

from ... import brief, grove_name, keys, messages
from ...config import load_config
from ...front_end import pick
from ...front_end.tmux import (
    fast_popup,
    grove_window,
    navigation,
    pane_state,
    rename,
    scratch_autosave,
)
from ...front_end.tmux.scratch import (
    _clear_state,
    _hide,
    current_position,
    flip_position,
    is_follow_enabled,
    move_scratch,
    save_current_size,
    size_has_drifted,
)
from ...grove import popup_app
from ...grove.source import inbox_keys, inbox_screen
from ...grove.tui import jump_bar
from ...harness.claude import patch_status
from ...harness.claude.patcher import find_binary
from ...lemon_watchers import detect_terminal_switch_source
from ...log import get_logger
from ...remote_groves import kept, opening, snapshots, terminal
from ...skills import refresh
from .. import attention, db, lemon_items, sections, undo, watcher_service
from . import (
    bar_click,
    bindings,
    claude_patch,
    error_screen,
    input_watchdog,
    loop_watchdog,
    off_loop,
    styles,
    unfocused_dim,
    utils,
)
from .briefs.attention_bar import AttentionBar
from .briefs.brief_pane import BriefPane
from .crash_logging import CrashLoggedApp
from .edits import (
    edit_dialogs,
    group_dialogs,
    handoff_dialog,
    inbox_brief_edit,
    inbox_edits,
    inbox_groups,
    inbox_hidden,
    onto_daemon,
)
from .help_screen import HelpScreen
from .inbox_content import InboxContent
from .live import changes, inbox_draw, inbox_frame, refresh_ticks, status_line
from .live.inbox_list import InboxList
from .notes import NotesPanel
from .rows import brief_cards, row_parts
from .status_notice import StatusLine
from .switching import double_activate, history_resume, inbox_switch
from .tables import row_keys, table_nav
from .tables.inbox_table import InboxTable
from .tables.table import ClickToActTable
from .utils import set_terminal_title
from .views import usage_view, view_modes
from .views.elsewhere_table import ElsewhereTable
from .views.history_table import HistoryTable
from .views.snoozed_table import SnoozedTable
from .views.usage_screen import UsageScreen
from .views.usage_view import UsageHeader
from .watchers import focus, session_names

_LOOP_STALL_SECONDS = 0.1
_INPUT_STALL_SECONDS = 2.0
_KEY_HINT_SECONDS = 10  # how long the footer's key hints stay up before yielding the row
_SIZE_POLL_SECONDS = 0.25
_GROVE_NAME_SECONDS = 5  # how soon a name or color given elsewhere reaches the header
_SIZE_SETTLING_SECONDS = 3.0  # how long after a resize the size is sampled every poll
_SIZE_IDLE_SECONDS = 2.0  # how often otherwise, so a one-step resize has a baseline to differ from

_log = get_logger("tui")

_W = ty.TypeVar("_W", bound=Widget)


def _asked(probe: abc.Callable[[str], bool | None], pane: str) -> tuple[float, bool | None]:
    return time.monotonic(), probe(pane)


class LemonaidApp(CrashLoggedApp):
    """Lemonaid TUI - attention inbox for your lemons."""

    CSS = styles.CSS

    def __init__(
        self,
        scratch_mode: bool = False,
        restored: brief.sidebar.Recorded = (None, ""),
    ) -> None:
        self.config = load_config()  # before super(), which reads the CSS variables
        super().__init__()
        self._jump_bar: jump_bar.JumpBar | None = None
        self._setup_keybindings()
        self.current_env = detect_terminal_switch_source()
        self._claude_patch_status: str | None = None
        self._claude_binary = find_binary()
        self._status_inputs: tuple[inbox_draw.Drawn, int, int] | None = None
        self._scratch_mode = scratch_mode
        self._restored = restored
        self._last_activation: double_activate.Activation | None = None
        self._focus_gained = 0.0  # monotonic seconds
        self._input_at = 0.0  # monotonic seconds of the last key or mouse event
        self._size_settling_until = 0.0
        self._size_polled_at = 0.0
        self._size_panes: int | None = None  # the `pane_state.version` sampled last
        self._undo_stack = undo.Stack()
        self._names = session_names.Scanner()
        self._attention = focus.Probe()
        self._loop_watchdog = loop_watchdog.Watchdog(_LOOP_STALL_SECONDS)
        self._ticks = refresh_ticks.Ticks(self)
        self._changes: changes.Changes | None = None  # made by the first tick
        self._input_watchdog = input_watchdog.Watchdog(self, _INPUT_STALL_SECONDS)
        self._dim = unfocused_dim.Dim(
            unfocused_dim.strength(self.config.tui.unfocused_dim), enabled=False
        )
        self._input_asked = 0.0  # monotonic seconds when the shown focus answer was asked
        self._filters.append(self._dim)
        self._exec_on_exit: tuple[str, list[str]] | None = None
        self._keys_shown = True
        self._hint_timer: Timer | None = None
        self._brief_cache = brief_cards.BriefCache()
        self._attention_mode = (
            attention.load()
        )  # before the event loop starts, so no first frame without it
        self._parts = row_parts.RowParts(
            self.config,
            lambda drain: self.run_worker(drain, group="project-names"),
            self._project_names_changed,
        )
        self._detached_channels: frozenset[str] = frozenset()
        self._resume_footer_shown = True
        # Enable ANSI colors for terminal transparency support
        if self.config.tui.transparent:
            self.ansi_color = True
            self.dark = True  # Use dark theme as base

    def _setup_keybindings(self) -> None:
        for b in bindings.app_bindings(self.config):
            self._bindings.bind(b.key, b.action, b.description, show=b.show, priority=b.priority)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        return bindings.permitted(
            action,
            brief_shown=self._brief_target is not None,
            overlaid=isinstance(self.screen, ModalScreen) or isinstance(self.focused, Input),
            searching=self._search_mode,
            history_focused=lambda: self.focused is self.query_one("#history_table", DataTable),
            resume_available=lambda: (
                self._selected_channel() in self._detached_channels or self._brief_local()
            ),
            brief_unselected=bool((pane := self._the(BriefPane)) and pane.unselected),
            on_elsewhere=isinstance(self.focused, ElsewhereTable)
            or (isinstance(self.focused, InboxTable) and self.focused.chosen() is not None),
        )

    def get_css_variables(self) -> dict[str, str]:
        return styles.css_variables(
            super().get_css_variables(), self.config.tui, self._uses_custom_active_row()
        )

    def _uses_custom_active_row(self) -> bool:
        return styles.uses_custom_active_row(
            self.config.tui.active_row_color, self.current_theme.dark
        )

    def _update_active_row_background(self) -> None:
        self.query_one("#main_table", ClickToActTable).set_class(
            self._uses_custom_active_row(), "-custom-active-row"
        )

    def compose(self) -> ComposeResult:
        lists = row_parts.Lists(self.config, self._parts, self._brief_cache, self._undo_stack)
        yield UsageHeader()
        with ContentSwitcher(initial="inbox_content", id="content_switcher"):
            yield InboxContent(
                self.config,
                self._sidebar,
                Input(
                    placeholder="Search name, brief, message, cwd, branch...", id="history_filter"
                ),
                InboxList(lists, self._refresh_inbox, self._attention_mode, id="inbox_list"),
                Static("", id="elsewhere_label"),
                ElsewhereTable(terminal.elsewhere(), id="elsewhere_table"),
                Static("", id="search_archive_label"),
                # History resumes a session, replacing the terminal you are sitting in.
                # That wants picking a row and committing to it to stay separate.
                HistoryTable(
                    lists,
                    self._back_to_inbox,
                    self._exec_here,
                    self._refresh_inbox,
                    id="history_table",
                ),
                SnoozedTable(lists, self._refresh_snoozed, id="snoozed_table"),
                *(
                    []
                    if self.config.tui.notes is None
                    else [NotesPanel(self.config.tui.notes, id="notes")]
                ),
                StatusLine(id="status"),
                id="inbox_content",
            )
            yield Vertical(
                AttentionBar(
                    self.config.tui.status_pulse_seconds,
                    lambda *args: self._content.summary_layout(*args),
                ),
                BriefPane(
                    self.config,
                    self._get_current_row_key,
                    self._attention.note,
                    self._brief_closed,
                ),
                id="brief_view",
            )
        yield Footer()

    def watch_theme(self, theme: str) -> None:
        # Text colours follow the theme's background; the next refresh redraws them.
        utils.use_light_theme(not self.current_theme.dark)
        if self.is_mounted and self._screen_stack:
            self._update_active_row_background()

    def _refresh_usage(self) -> None:
        if not self.config.usage.overall_pace:
            return

        def load() -> None:
            self.call_from_thread(self._show_usage, usage_view.read_samples(self.config.usage))

        self.run_worker(load, thread=True, group="usage", exclusive=True)

    def _show_usage(self, current: dict) -> None:
        for header in self.query(UsageHeader):  # none while the screen recomposes
            usage_view.show(header, current, self.config.usage)

    def _show_grove(self, grove: grove_name.GroveName) -> None:
        for header in self.query(UsageHeader):
            header.show_grove(grove)

    def _refresh_grove_name(self) -> None:
        def load() -> None:
            self.call_from_thread(self._show_grove, grove_name.current())

        self.run_worker(load, thread=True, group="grove-name", exclusive=True)

    def on_mount(self) -> None:
        self._loop_watchdog.start()
        self._input_watchdog.start()
        self.title = "lemonaid"
        self.sub_title = "attention inbox"
        if keys.inbox_key_collisions(self.config.tui.keybindings):
            self.notify(
                f"[tui.keybindings] inbox = {self.config.tui.keybindings.inbox!r} is already "
                'bound to something else, so it does nothing. Set another key, or "" to silence this.',
                severity="warning",
                timeout=10,
            )
        if (
            self._scratch_mode
            and self.config.tmux_session.autosave_scratch_size
            and os.environ.get("TMUX_PANE")
        ):
            scratch_autosave.install_guards()
            self._size_observer = scratch_autosave.Observer()
            self.set_interval(_SIZE_POLL_SECONDS, self._poll_size)
        if os.environ.get("TMUX"):
            self.run_worker(
                lambda: fast_popup.warm_ahead("grove", self.config.tmux_session.popup_margin),
                thread=True,
                group="grove-popup",
            )
            self.run_worker(grove_window.warm, thread=True, group="grove-window")
        self._refresh_usage()
        self.set_interval(self.config.usage.poll_seconds, self._refresh_usage)
        self._refresh_grove_name()
        self.set_interval(_GROVE_NAME_SECONDS, self._refresh_grove_name)
        utils.use_light_theme(not self.current_theme.dark)
        self._update_active_row_background()
        # Apply transparent styles if configured
        if self.config.tui.transparent:
            self.screen.styles.background = "transparent"
            self.query_one("#main_table", DataTable).styles.background = "transparent"
            self.query_one("#other_sources_table", DataTable).styles.background = "transparent"
            self.query_one("#history_table", DataTable).styles.background = "transparent"

        self._content.build_tables(
            self._content.wants_cards(self.size.width, self.size.height), history_marker=False
        )

        self._refresh_inbox()
        self.query_one("#main_table", DataTable).focus()
        if self._scratch_mode:
            self.query_one(BriefPane).sync(restoring=True, recorded=self._restored)
        self.set_interval(self.config.tui.refresh_interval, self._tick)
        self.call_later(self._check_claude_patch)
        self.call_later(self._refresh_skills)
        self.call_later(lambda: self._content.stretch(self.size.width))
        # Kick Footer to pick up dynamically-bound keys
        self.refresh_bindings()
        self._show_keys(True)
        self._hint_timer = self.set_timer(_KEY_HINT_SECONDS, lambda: self._show_keys(False))

    def on_unmount(self) -> None:
        self._loop_watchdog.stop()
        self._input_watchdog.stop()
        if self._changes is not None:
            self._changes.close()

    def _refresh_skills(self) -> None:
        """Bring installed skills up to date after an upgrade, saying so only when it did something."""
        result = refresh.refresh_installed()
        message = refresh.notice(result)
        if message:
            self.notify(message, severity="warning" if result.failed else "information", timeout=15)

    def _check_claude_patch(self) -> None:
        if not self._claude_binary:
            self._claude_patch_status = None
            return

        self.run_worker(self._run_claude_patch_check(self._claude_binary), exclusive=True)

    async def _run_claude_patch_check(self, binary: Path) -> None:
        self._set_patch_status(await patch_status.check_status_in_child(binary))

    def _set_patch_status(self, status: str) -> None:
        """Set the patch status and redraw the status line from the last draw, with no database read."""
        self._claude_patch_status = status
        if self._status_inputs is not None and self._mode is None and self._brief_target is None:
            self._show_inbox_status(*self._status_inputs)

    def on_app_focus(self) -> None:
        """Refresh when the app regains focus."""
        self._attention.input_at = 0.0
        if self._user_changed_focus():
            self._focus_gained = time.monotonic()
            self._last_activation = None
        self._refresh_inbox()
        self._recheck_pane_focus()

    def on_app_blur(self) -> None:
        if self._user_changed_focus():
            self._last_activation = None
        self._recheck_pane_focus()

    def _recheck_pane_focus(self) -> None:
        """Ask tmux off the event loop, so the dim follows a pane switch at once."""
        pane = os.environ.get("TMUX_PANE")
        if self._scratch_mode and pane and self.config.tui.unfocused_dim != "off":
            self.run_worker(
                lambda: self.call_from_thread(
                    self._set_input_active, *_asked(focus.pane_receives_keys, pane)
                ),
                thread=True,
                group="pane-focus",
            )

    def _user_changed_focus(self) -> bool:
        """False for the blur and focus a keep-focus show causes in this pane itself."""
        return not double_activate.is_own_focus_cycle(
            self._last_activation, time.monotonic(), self.config.tui.double_activate_ms
        )

    def _update_input_indicator(self) -> None:
        pane = os.environ.get("TMUX_PANE") if self._scratch_mode else None
        if pane:
            self._set_input_active(*_asked(self._attention.has_keys, pane))

    def _set_input_active(self, asked: float, active: bool | None) -> None:
        # Probes overlap, on the event loop and in workers, and one asked earlier can
        # answer last.
        if active is None or asked < self._input_asked:
            return

        self._input_asked = asked
        self.set_class(active, "-input-active")
        self.set_class(not active, "-input-inactive")
        dim = self.config.tui.unfocused_dim != "off" and not active
        if dim != self._dim.enabled:
            self._dim.enabled = dim
            for widget in (self.screen, *self.screen.walk_children(with_self=False)):
                widget._styles_cache.clear()
                widget.refresh()

    def _poll_size(self) -> None:
        """Sample the scratch pane's size while a resize settles. Between resizes, sample it
        when the scout host sees tmux's panes change, or without the host, less often."""
        now = time.monotonic()
        panes = pane_state.version(None)
        changed, self._size_panes = panes != self._size_panes, panes
        if now >= self._size_settling_until and (
            not changed if panes is not None else now - self._size_polled_at < _SIZE_IDLE_SECONDS
        ):
            return

        self._size_polled_at = now
        self._size_observer.poll(now)

    def on_resize(self, event: events.Resize) -> None:
        self._size_settling_until = time.monotonic() + _SIZE_SETTLING_SECONDS
        if self._changes is not None:
            self._changes.mark()  # the next tick draws at the new size
        # self.size still reports the old width while this event is being handled,
        # so every decision here keys off the size the event carries.
        width = event.size.width
        cards = self._content.wants_cards(width, event.size.height)
        # Cards and columns are different column sets, so crossing that threshold
        # rebuilds the tables rather than just restretching them.
        crossed = cards != self._content.cards
        _log.info(
            "resize %sx%s -> %s%s",
            width,
            event.size.height,
            "cards" if cards else "columns",
            " (changed)" if crossed else "",
        )
        if crossed:
            self._content.cards = cards
            self._content.build_tables(cards, history_marker=True)

        # Stretch before refilling: a card truncates to the width its column was
        # stretched to, which is not the placeholder width table_setup gave it.
        self._content.stretch(width)
        if crossed:
            self._refresh_inbox()

    def _sidebar(self) -> bool | None:
        if not self._scratch_mode:
            return None

        return current_position(self.config.tmux_session.scratch_position) == "left"

    @property
    def _content(self) -> InboxContent:
        return self.query_one(InboxContent)

    def _the(self, widget: type[_W]) -> _W | None:
        """The one *widget*, or None before the screen is up or after it is torn down."""
        if not self._screen_stack:
            return None

        try:
            return self.query_one(widget)
        except NoMatches:
            return None

    @property
    def _mode(self) -> view_modes.Mode | None:
        content = self._the(InboxContent)
        return content.mode if content else None

    @property
    def _search_mode(self) -> bool:
        content = self._the(InboxContent)
        return bool(content and content.searching)

    def _get_current_row_key(self) -> str | None:
        return row_keys.notification_at_cursor(self._content.active_table())

    def _project_names_changed(self) -> None:
        if self._mode is view_modes.HISTORY:
            self._refresh_history()
        else:
            self._refresh_inbox()

    def _refresh_notifications(self) -> None:
        """Textual's: draw the toasts. Textual also calls it whenever a screen resumes (at
        startup, and as each dialog closes) and as toasts come and go, and the inbox has
        always refreshed then too, so it still does.
        """
        super()._refresh_notifications()
        self._refresh_inbox()

    def _refresh_inbox(self, *, stay_on_unread: bool = False) -> None:
        if not self.is_running:
            return  # a timer tick during shutdown, while the screen's widgets are being removed

        self._update_input_indicator()
        self._content.refresh_notes()
        if self._brief_target is not None:
            self._wake_expired_snoozes()
            self.query_one(BriefPane).update_brief(
                self._brief_target, self.query_one(BriefPane).unread()
            )
            return

        # Alternate views own the screen; the periodic tick still needs to wake
        # expired snoozes so they're waiting when the inbox comes back.
        if self._mode is not None:
            self._wake_expired_snoozes()
            if self._mode is view_modes.SNOOZED:
                self._refresh_snoozed()
            return

        self._wake_expired_snoozes()
        self._names.maybe_scan(lambda: self.call_from_thread(self._fetched))

        drawn = self._content.inbox.refresh_list(
            focused=self._attention.ttys(),
            env_filter=self._env_filter(),
            search_text=self._search_text(),
            stay_on_unread=stay_on_unread,
            **self._draw_args(),
        )
        self._inbox_drawn(drawn)

    def _env_filter(self) -> str | None:
        return self.current_env if self.current_env != "unknown" else None

    def _search_text(self) -> str | None:
        return self._content.filter_text if self._search_mode else None

    def _draw_args(self) -> dict[str, ty.Any]:
        return {
            "detached": self._detached_channels,
            "cards": self._content.cards,
            "width": self.size.width,
            "height": self.size.height,
            "card_width": self._content.card_width(),
            "card_shape": self._content.card_shape,
        }

    def _tick(self) -> None:
        """The periodic refresh, whose reads run on a worker so a slow one never holds input."""
        if not self.is_running or self._ticks.busy:
            return

        if self._mode is not None:
            self._refresh_inbox()
            return

        if self._brief_target is not None:
            self._refresh_inbox()

        self._content.refresh_notes()
        self._content.refill_elsewhere()
        self._names.maybe_scan(lambda: self.call_from_thread(self._fetched))
        inbox = self._content.inbox
        if self._changes is None:
            self._changes = changes.Changes(
                db.get_db_path(),
                (brief.store.briefs_dir(), messages.store.mailbox_root()),
                changes.hub(),
            )
            inbox.fetched = self._changes.mark
        found = self._changes
        request = inbox.request(frozenset(), self._env_filter(), self._search_text())
        pane = os.environ.get("TMUX_PANE") if self._scratch_mode else None

        def load() -> tuple[tuple[float, bool | None], inbox_frame.Frame | None]:
            watcher_service.ensure()
            self._set_detached_channels(watcher_service.detached())
            self._wake_expired_snoozes()
            keys = _asked(self._attention.has_keys, pane) if pane else (0.0, None)
            asked = dataclasses.replace(request, focused=self._attention.ttys())
            wanted = dataclasses.replace(asked, seq=0), snapshots.version(time.time())
            if not found.due(wanted, time.monotonic()):
                return keys, None

            return keys, inbox.load(asked)

        def done(loaded: tuple[tuple[float, bool | None], inbox_frame.Frame | None]) -> None:
            self._set_input_active(*loaded[0])
            if loaded[1] is not None and self.is_running and self._brief_target is not None:
                self._observe_attention(loaded[1])
                return

            if (
                loaded[1] is not None
                and self.is_running
                and self._brief_target is None
                and self._mode is None
                and not inbox.repeats(loaded[1], self._input_at, **(args := self._draw_args()))
                and (drawn := inbox.draw(loaded[1], **args))
            ):
                self._inbox_drawn(drawn)

        self._ticks.run(load, done)

    def _fetched(self) -> None:
        """A background fetch stored something the next load reads; load it now."""
        if self._changes is not None:
            self._changes.mark()
        self._tick()

    def _observe_attention(self, frame: inbox_frame.Frame) -> None:
        self.query_one(AttentionBar).observe(frame.active)

    def _inbox_drawn(self, drawn: inbox_draw.Drawn) -> None:
        inbox = self._content.inbox
        if inbox.last_frame is not None:
            self._observe_attention(inbox.last_frame)
        self.set_class(bool(drawn.unread), "-unread")
        self._refresh_resume_binding()

        archive_count = 0
        elsewhere_count = self._content.refill_elsewhere()
        if self._search_mode:
            archive_count = self._refresh_history()
            show_archive = self._content.place_archive(drawn, archive_count)
            self.set_class(show_archive, "-search-archive")
            if not show_archive and self.focused is self._content.history:
                inbox.main.focus()
        else:
            self.set_class(False, "-search-archive")
            self._content.hide_archive()

        self._show_inbox_status(drawn, elsewhere_count, archive_count)

    def _show_inbox_status(
        self, drawn: inbox_draw.Drawn, elsewhere_count: int, archive_count: int
    ) -> None:
        self._status_inputs = (drawn, elsewhere_count, archive_count)
        inbox = self._content.inbox
        position = current_position(self.config.tmux_session.scratch_position)
        dimension = "width" if position == "left" else "height"
        self._content.set_status(
            status_line.inbox_status(
                drawn.unread,
                drawn.read,
                self.current_env,
                (drawn.matches, elsewhere_count, archive_count) if self._search_mode else None,
                self._claude_patch_status == "unpatched",
                dimension
                if self._scratch_mode
                and is_follow_enabled()
                and size_has_drifted(position, getattr(self.size, dimension))
                else "",
                self.config.tui.keybindings.save_size,
                inbox.arrangement.error,
                round(self._loop_watchdog.worst(time.monotonic()) * 1000)
                if self.config.tui.show_loop_stalls
                else 0,
            )
        )

    def action_toggle_attention_mode(self) -> None:
        if self._mode is not None:
            return

        self._attention_mode = not self._attention_mode
        self._content.inbox.attention = self._attention_mode
        self._refresh_inbox()
        self.run_worker(
            lambda: attention.save_latest(lambda: self._attention_mode),
            thread=True,
            group="attention-mode",
        )
        self.notify(
            "Attention mode on" if self._attention_mode else "Attention mode off", timeout=2
        )

    def action_toggle_fold(self) -> None:
        if self._mode is not None:
            return

        inbox = self.query_one(InboxList)
        inbox.fold_open = not inbox.fold_open
        self._refresh_inbox()

    def action_back(self) -> None:
        """Escape: leave history for the inbox, otherwise whatever quit does, except that
        it never hides the scratch pane: an Escape meant for a view that just closed would.
        """
        if self._mode is view_modes.HISTORY and self._brief_target is None:
            self._set_mode(view_modes.HISTORY, False)
            return

        nothing_open = (
            self._brief_target is None
            and self._mode is not view_modes.SNOOZED
            and not self._search_mode
        )
        if self._scratch_mode and nothing_open:
            return

        self.action_quit()

    def action_quit(self) -> None:
        """Quit the app, or just hide the pane in scratch mode.

        In history mode, q quits directly (use h to return to active view).
        The snoozed list is a subview, so q backs out of it instead.
        """
        if self._brief_target is not None:
            self.query_one(BriefPane).dismiss()
            return

        if self._mode is view_modes.SNOOZED:
            self._set_mode(self._mode, False)
            return

        if self._search_mode:
            self._stop_search()
            return

        if self._scratch_mode:
            self._hide_scratch_pane()
        else:
            self.exit()

    def action_quit_process(self) -> None:
        """Quit lma, even in the scratch pane, where `q` only hides it."""
        self.exit()

    def _toggle_mode(self, mode: view_modes.Mode) -> None:
        leaving = self._mode
        if leaving is not None:
            self._set_mode(leaving, False)
        if leaving is not mode:
            self._set_mode(mode, True)

    def action_toggle_history(self) -> None:
        self._toggle_mode(view_modes.HISTORY)

    def action_grove(self, block: str = "") -> None:
        """Open the grove, zoomed into the block numbered *block* if there is one."""
        if os.environ.get("TMUX") and popup_app.wants_popup(self.size.width, self.size.height):
            fast_popup.show(
                "grove", self.config.tmux_session.popup_margin, popup_app.TITLE, zoom=block
            )
            return

        inbox = self.query_one(InboxList)
        self.push_screen(
            inbox_screen.for_inbox(
                lambda: inbox.last_frame, self.config, rename.session, inbox.grove, block
            ),
            self._grove_chose,
        )

    def _grove_chose(self, channel: str | None) -> None:
        if not channel:
            return

        frame = self.query_one(InboxList).last_frame
        notification = (
            next((n for n in frame.active.rows if n.channel == channel), None) if frame else None
        )
        if notification is None:
            with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
                notification = db.get_by_channel(conn, channel, unread_only=False)
        if notification is not None:
            self._activate_lemon(notification)
        elif opening.is_far(channel) and (
            problem := self._content.elsewhere.elsewhere.show(channel)
        ):
            self.notify(problem, severity="warning")

    def action_toggle_usage(self) -> None:
        self.push_screen(UsageScreen(self.config))

    def action_toggle_snoozed(self) -> None:
        self._toggle_mode(view_modes.SNOOZED)

    def action_help(self) -> None:
        """Show the key reference.

        The footer is one row and truncates in a sidebar, so the full list lives
        in a modal that gets the whole pane. The startup peek at the footer is
        left alone - it is a reminder that keys exist, not the reference.
        """
        self._stop_hint_timer()
        self._show_keys(False)
        self.push_screen(HelpScreen(bindings.help_keys(self.config), wide=not self._content.cards))

    def action_toggle_notes(self) -> None:
        self._content.notes_open = not self._content.notes_open
        self._refresh_inbox()  # refreshes the notes, then sizes the cards to them

    def on_notes_panel_resized(self, _message: NotesPanel.Resized) -> None:
        self._refresh_inbox()

    def action_toggle_keys(self) -> None:
        # An explicit toggle outranks the startup timer, which would otherwise
        # hide the hints part-way through the user reading them.
        self._stop_hint_timer()
        self._show_keys(not self._keys_shown)

    def _stop_hint_timer(self) -> None:
        if self._hint_timer is not None:
            self._hint_timer.stop()
            self._hint_timer = None

    def _show_keys(self, shown: bool) -> None:
        self._keys_shown = shown
        if self._brief_target is not None or not self.is_running:
            return  # not running: the hint timer firing during shutdown, as widgets are removed

        self.query_one(Footer).display = shown
        self.query_one("#status", Static).display = not shown

    def _refresh_resume_binding(self) -> None:
        resume_footer_shown = (
            self._selected_channel() in self._detached_channels or self._brief_local()
        )
        if resume_footer_shown != self._resume_footer_shown:
            self._resume_footer_shown = resume_footer_shown
            self._set_binding_footer("resume_detached", show=resume_footer_shown)
            self.refresh_bindings()

    def _wake_expired_snoozes(self) -> None:
        with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
            woken = db.wake_expired(conn)
        for channel in woken:
            _log.info("snooze expired: %s", channel)

    def _set_binding_footer(
        self, action: str, *, show: bool | None = None, label: str | None = None
    ) -> None:
        bindings.set_footer(self._bindings.key_to_bindings, action, show=show, label=label)

    def _set_mode(self, mode: view_modes.Mode, enabled: bool) -> None:
        if enabled and self._search_mode:
            self._stop_search(refresh=False)
        self._content.show_mode(mode, enabled)

        for action, show, label in view_modes.footer(mode, enabled):
            self._set_binding_footer(action, show=show, label=label)
        if mode.select_label and enabled and self._resume_footer_shown:
            self._resume_footer_shown = False
            self._set_binding_footer("resume_detached", show=False)
        self.refresh_bindings()
        if mode is view_modes.HISTORY:
            self.set_class(enabled, "-history")

        self.sub_title = mode.sub_title if enabled else "attention inbox"
        if not enabled:
            self._refresh_inbox()
            self._content.inbox.main.focus()
        elif mode is view_modes.HISTORY:
            self._refresh_history()
        elif mode is view_modes.SNOOZED:
            self._refresh_snoozed()
        if enabled:
            self.query_one(mode.table_id, DataTable).focus()

    def _set_history_mode(self, enabled: bool) -> None:
        self._set_mode(view_modes.HISTORY, enabled)

    def _refresh_history(self) -> int:
        return self._content.refill_history(
            self.current_env if self.current_env != "unknown" else None
        )

    def _refresh_snoozed(self) -> None:
        self._content.refill_snoozed()

    def _undoable(self, entry: undo.Entry) -> None:
        self._undo_stack.push(entry)
        self.notify(f"{entry.description} — press {utils.undo_key(self.config)} to undo")

    def _double_activate(self) -> bool:
        """Whether a single activation should only show the lemon: tmux follow mode, opted in."""
        return (
            self.config.tui.double_activate_focus
            and self._scratch_mode
            and is_follow_enabled()
            and self._mode is None
        )

    def _activate_lemon(self, notification: db.Notification) -> None:
        if not self._double_activate():
            self._switch_to_notification(notification)
            return

        key, previous, now = str(notification.id), self._last_activation, time.monotonic()
        window_ms = self.config.tui.double_activate_ms
        # A click that focused the inbox pane is never a second activation.
        just_focused = now - self._focus_gained <= window_ms / 1000
        # A lemon already shown beside the inbox takes focus however long ago it was shown.
        if double_activate.is_double(previous, key, now, window_ms) or (
            not just_focused
            and focus.is_behind_scratch(notification, os.environ.get("TMUX_PANE", ""))
        ):
            self._last_activation = None
            self._switch_to_notification(notification)
        elif self._switch_to_notification(notification, keep_focus=True):
            # Stamped once the switch is done: its tmux calls can outlast the window,
            # and the second click is only handled after they finish.
            self._last_activation = (key, time.monotonic())

    def _switch_to_notification(
        self, notification: db.Notification, *, keep_focus: bool = False
    ) -> bool:
        # A lemon that cannot just be shown (its pane is gone) takes the full path, errors and all.
        if not (
            keep_focus and double_activate.show_keeping_focus(notification, self.config)
        ) and not inbox_switch.switch_to(
            self, notification, self.config, self._archive_notification
        ):
            return False

        if self._search_mode and self.config.inbox.close_search_on_switch:
            self._stop_search()

        # We already know where a successful in-app switch went. Reflect that
        # immediately instead of waiting for the next tmux poll; the periodic
        # lookup remains authoritative for switches made outside lemonaid.
        tty = notification.metadata.get("tty")
        if isinstance(tty, str) and tty:
            self._attention.note(tty)
            self._refresh_inbox()

        # In scratch mode the pane hides after navigation, unless follow
        # mode is on - there the hook re-shows it in the target window.
        if self._scratch_mode and not is_follow_enabled():
            self._hide_scratch_pane()

        return True

    def action_resume_detached(self) -> None:
        """Resume the selected row only when its pane is known to be gone."""
        if self._selected_channel() not in self._detached_channels and not self._brief_local():
            return

        if not (key := row_keys.notification_at_cursor(self._content.inbox.main)):
            return

        if (notification := row_keys.notification(key)) is None:
            error_screen.show(self, "That session is gone", "Its row was removed from the inbox.")
        elif not inbox_draw.can_resume_detached(notification, self.config):
            inbox_switch.resume_unavailable(self)
        else:
            self._switch_to_notification(notification)

    def _back_to_inbox(self, notification: db.Notification) -> None:
        """A session resumed from history that never stopped: show it in the inbox."""
        if not self._search_mode:
            self._set_history_mode(False)
        self._refresh_inbox()
        self.notify(f"{notification.name or notification.channel} is running - back in the inbox")
        self._switch_to_notification(notification)

    def _exec_here(self, cwd: str, argv: list[str]) -> None:
        self._exec_on_exit = (cwd, argv)
        self.exit()

    def _resume_session(self, *, copy_only: bool = False) -> None:
        """Resume the selected history session."""
        mode: history_resume.Mode = (
            "copy" if copy_only else ("tmux" if self._scratch_mode else "exec")
        )
        here_tty = (
            os.ttyname(0) if mode == "exec" and navigation.is_inside_tmux() and os.isatty(0) else ""
        )
        done = self.query_one(HistoryTable).resume(mode, here_tty)
        if done and done.kind == "started":
            if self._search_mode and self.config.inbox.close_search_on_switch:
                self._stop_search()
            if not is_follow_enabled():
                self._hide_scratch_pane()

    def action_copy_resume(self) -> None:
        """Copy the resume command for the selected history session."""
        if self._mode is view_modes.HISTORY or self._search_mode:
            self._resume_session(copy_only=True)

    def action_tmux_resume(self) -> None:
        """Spawn a new tmux session around the selected history entry."""
        if self._mode is view_modes.HISTORY or self._search_mode:
            self.query_one(HistoryTable).resume_in_new_session()

    def action_filter_history(self) -> None:
        """Search inbox rows, or focus the existing history filter."""
        if self._mode is not view_modes.HISTORY and not self._search_mode:
            self._content.start_search()
            self.sub_title = "search"
            self.set_class(True, "-search")
            self._refresh_inbox()
        self._content.open_search_box()

    def _stop_search(self, *, refresh: bool = True) -> None:
        self._content.stop_search()
        self.sub_title = "attention inbox"
        self.set_class(False, "-search")
        if refresh:
            self._refresh_inbox()
            self._content.inbox.main.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "history_filter":
            self._content.filter_text = event.value
            if self._search_mode:
                self._refresh_inbox()
            elif self._mode is view_modes.HISTORY:
                self._refresh_history()

    def on_key(self, event: events.Key) -> None:
        """Handle special keys in the filter input."""
        if event.key == "f12" and self._scratch_mode:
            event.prevent_default()
            event.stop()
            if not self.query_one(BriefPane).switching:  # a switch in flight wakes it twice
                self.query_one(BriefPane).sync()
            # The follow hook sends it after moving this pane, so the focused pane has changed.
            self._attention.focused_at = 0.0
            self._refresh_inbox()
            return

        if not (
            isinstance(self.focused, Input)
            and self.focused.id == "history_filter"
            and event.key in ("down", "enter", "escape", "tab")
        ):
            return

        event.prevent_default()
        event.stop()
        stacked = self._content.stacked()
        if (
            event.key == "tab"
            and self._search_mode
            and table_nav.first_shown(stacked) is self._content.elsewhere
        ):
            self._content.elsewhere.action_look()
        elif event.key != "escape":  # keep the filter, and move to the rows it matches
            table_nav.into_results(
                self._content.stacked() if self._search_mode else (self._content.history,)
            )
        elif self._search_mode:
            self._stop_search()
        else:
            self._content.clear_history_filter()
            self._refresh_history()
            self._content.history.focus()

    def _focused_table(self) -> DataTable:
        focused = self.focused
        if isinstance(focused, DataTable):
            return focused
        return self.query_one("#main_table", DataTable)

    def action_cursor_up(self) -> None:
        if self._brief_target is not None:
            self.query_one(BriefPane).navigate(-1, self._detached_channels)
        else:
            table_nav.up(self._focused_table(), self._content.stacked())

    def action_cursor_down(self) -> None:
        if self._brief_target is not None:
            self.query_one(BriefPane).navigate(1, self._detached_channels)
        else:
            table_nav.down(self._focused_table(), self._content.stacked())

    def action_cursor_first(self) -> None:
        """Move to the top row: the main table's first, pins included."""
        table_nav.to_end(self._focused_table(), self.query_one(InboxList).main, last=False)

    def action_cursor_last(self) -> None:
        """Move to the bottom row of the focused table; in the inbox, a folded group stays folded."""
        table_nav.to_end(self._focused_table(), self.query_one(InboxList).main, last=True)

    def _brief_closed(self) -> None:
        self._show_keys(self._keys_shown)
        self._refresh_inbox()

    def action_select(self) -> None:
        """Select the current row (same as Enter). No-op on non-switchable table."""
        table = self._focused_table()
        if (self._mode is view_modes.HISTORY or self._search_mode) and table.id == "history_table":
            self._resume_session()
        elif self._mode is view_modes.SNOOZED and table.id == "snoozed_table":
            self._content.snoozed.wake()
        elif table.id in ("main_table", "elsewhere_table"):
            table.action_select_cursor()

    def action_select_brief(self) -> None:
        self.action_select()

    def action_refresh(self) -> None:
        if self._brief_target is not None:
            self.query_one(BriefPane).update_brief(
                self._brief_target, self.query_one(BriefPane).unread()
            )
            return

        self._refresh_inbox()

    def _focused_row_id(self) -> int | None:
        table = self._focused_table()
        return (
            row_keys.key_id(row_keys.at_row(table, table.cursor_row)) if table.row_count else None
        )

    def action_mark_read(self) -> None:
        if (found := self._focused_row_id()) is not None and (
            entry := inbox_edits.mark_read(found)
        ):
            self._undo_stack.push(entry)
            self._refresh_inbox(stay_on_unread=True)  # keep the cursor on unread rows

    def action_mark_unread(self) -> None:
        if (found := self._focused_row_id()) is not None and (
            entry := inbox_edits.mark_unread(found)
        ):
            self._undo_stack.push(entry)
            self._refresh_inbox()

    def action_hide(self) -> None:
        table = self._focused_table()
        if (
            self._mode is None
            and table.id in {"main_table", "other_sources_table"}
            and (notification := row_keys.notification(row_keys.notification_at_cursor(table)))
        ):
            message = inbox_hidden.toggle(self._content.inbox, notification)
        else:
            message = "Hide/show is available on a lemon in the inbox; exit this view first"
        self._stop_hint_timer()
        self._show_keys(False)
        self.query_one(StatusLine).show_notice(message)

    def action_edit_brief(self) -> None:
        """Edit the brief shown, or else the brief of the lemon under the inbox's cursor."""
        if self._brief_target is not None:
            shown = self.query_one(BriefPane).single_brief()
            message = (
                inbox_brief_edit.edit(self, *shown, pick.around_caller())
                if shown
                else inbox_brief_edit.SEVERAL_BRIEFS
            )
            if message:
                self.notify(message, severity="warning")
            return

        table = self._focused_table()
        notification = (
            row_keys.notification(row_keys.notification_at_cursor(table))
            if self._mode is None and table.id in {"main_table", "other_sources_table"}
            else None
        )
        path = inbox_brief_edit.row_brief(notification) if notification else None
        if notification is None:
            message = "Editing a brief is available on a lemon in the inbox; exit this view first"
        elif path is None:
            message = "No attached brief to edit"
        else:
            title = notification.name or path.stem
            message = inbox_brief_edit.edit(self, path, title, pick.around_caller())
        if message:
            self._stop_hint_timer()
            self._show_keys(False)
            self.query_one(StatusLine).show_notice(message)

    def action_archive(self) -> None:
        """Archive the selected session (removes from active list)."""
        if (found := self._focused_row_id()) is not None:
            self._archive_notification(found)

    def _archive_notification(self, notification_id: int) -> None:
        if entry := inbox_edits.archive(notification_id):
            self._refresh_inbox()
            self._undoable(entry)

    def _row_channels(self) -> list[str]:
        return row_keys.channels(self._content.active_table())

    def _selected_channel(self) -> str | None:
        """The channel of the row under the cursor, in the main list only."""
        found = None if self._mode is not None else self._selected_notification()
        return found.channel if found else None

    def _groups_at_cursor(self, edit: abc.Callable[[InboxList], None]) -> None:
        """Group and pin edits act on the main list only, and not under a brief."""
        if self._mode is None and self._brief_target is None:
            edit(self._content.inbox)

    def action_pin(self) -> None:
        self._groups_at_cursor(inbox_groups.pin_at_cursor)

    def action_toggle_group(self) -> None:
        self._groups_at_cursor(inbox_groups.toggle_group_at_cursor)

    def action_move_pin_up(self) -> None:
        self._groups_at_cursor(lambda inbox: inbox_groups.move_at_cursor(inbox, -1))

    def action_move_pin_down(self) -> None:
        self._groups_at_cursor(lambda inbox: inbox_groups.move_at_cursor(inbox, 1))

    def action_group_tree(self) -> None:
        self._groups_at_cursor(inbox_groups.tree_at_cursor)

    def action_group_add(self) -> None:
        self._groups_at_cursor(inbox_groups.add_at_cursor)

    def action_group_remove(self) -> None:
        self._groups_at_cursor(inbox_groups.remove_at_cursor)

    def action_group_color(self) -> None:
        self._groups_at_cursor(inbox_groups.recolor_at_cursor)

    def _select_channel(self, channel: str) -> None:
        row_keys.select_channel(self._content.active_table(), channel)

    def _selected_notification(self) -> db.Notification | None:
        return row_keys.notification(self._get_current_row_key())

    def action_handoff(self) -> None:
        if self._mode is None and (notification := self._selected_notification()):
            handoff_dialog.open_dialog(self, notification.channel, self.config)

    def action_onto_daemon(self) -> None:
        if self._mode is None and (notification := self._selected_notification()):
            onto_daemon.start(self, notification)

    def action_snooze(self) -> None:
        """Snooze the selected session out of the inbox for a chosen duration."""
        if self._mode is None and (notification := self._selected_notification()):
            edit_dialogs.snooze(self, notification, self.config, self._snoozed)

    def _snoozed(self, entry: undo.Entry) -> None:
        self._refresh_inbox()
        self._undoable(entry)

    def action_undo(self) -> None:
        """Reverse the most recent undoable inbox change."""
        if (entry := self._undo_stack.peek()) is None:
            self.notify("Nothing to undo", severity="information")
            return

        unwritten = inbox_edits.undo_latest(self._undo_stack, entry)
        if isinstance(unwritten, str):
            self.notify(unwritten, severity="warning")
            return

        for path in unwritten:
            self.notify(f"Couldn't update the Groups: line in {path}", severity="warning")
        self._retarget_brief()
        self._refresh_view()
        self.notify(f"Undid: {entry.description}")

    def _refresh_view(self) -> None:
        if self._mode is view_modes.HISTORY:
            self._refresh_history()
        elif self._mode is view_modes.SNOOZED:
            self._refresh_snoozed()
        else:
            self._refresh_inbox()

    def action_rename(self) -> None:
        """Rename the selected session, or the group whose header is under the cursor."""
        if (
            self._brief_target is None
            and self._mode is None
            and (group := inbox_groups.selected_group(self._content.inbox))
        ):
            group_dialogs.rename(self._content.inbox, group, "Rename Group")
            return

        if notification := self._selected_notification():
            edit_dialogs.rename(self, notification, self._renamed)

    def _renamed(self, entry: undo.Entry) -> None:
        self._undo_stack.push(entry)
        if self._mode is view_modes.HISTORY:
            self._refresh_history()
        else:
            self._retarget_brief()
            self._refresh_inbox()

    def _retarget_brief(self) -> None:
        if self._brief_target is not None and (notification := self._selected_notification()):
            self.query_one(BriefPane).retarget(notification)

    @property
    def _brief_target(self) -> brief.target.Target | None:
        """The brief shown in place of the inbox, if one is."""
        pane = self._the(BriefPane)
        return pane.target if pane else None

    def _set_brief_view(self, found: brief.target.Target | None) -> None:
        self.query_one(BriefPane).set_view(found)

    def action_brief(self) -> None:
        """Show a brief in the sidebar, or use a popup if it is unavailable."""
        if self._brief_target is not None:
            self.action_quit()
            return

        if not (key := self._get_current_row_key()):
            return  # a group header, or an empty list

        notification = row_keys.notification(key)
        target = (
            self.query_one(BriefPane).target_for(notification, fresh=True) if notification else None
        )
        if not target or not (target.attached or target.dirs):
            error_screen.show(
                self, "No brief to show", "No brief or directory is recorded for this session."
            )
            return

        if not (
            self._scratch_mode
            and is_follow_enabled()
            and self._mode is None
            and current_position(self.config.tmux_session.scratch_position) == "left"
            and notification is not None
            and self.query_one(BriefPane).toggle(notification, target, self._detached_channels)
        ):
            brief.popup.open_popup(target)

    def action_inbox(self) -> None:
        """Leave a brief view for the inbox list."""
        if self._brief_target is not None:
            self.query_one(BriefPane).dismiss()

    def action_jump_unread(self) -> None:
        """Jump directly to the earliest unread session."""
        if not self._content.inbox.jump_unread():
            self.notify("No unread notifications", severity="information")

    def action_jump_to_number(self, digit: str) -> None:
        """Start a grove key with its block's digit, then switch to the lemon it names.

        Inbox only. In history Enter resumes rather than switches, and a resume
        is too costly to hang on a key or two. The lower table has no keys for
        the same reason in reverse: nothing there can be switched to at all.
        """
        inbox = self._content.inbox
        if self._mode is not view_modes.HISTORY and inbox.display and inbox.grove:
            self._jump_bar = inbox_keys.jump_bar(inbox.grove, digit)
            self.screen.mount(self._jump_bar)
            self._zoom_inbox(self._jump_bar.zoom)

    def _zoom_inbox(self, zoom: tuple[str, str]) -> None:
        """Show only the typed key's block, and mark its tree, or the whole inbox again for ("", "")."""
        inbox = self._content.inbox
        if inbox.zoom != zoom:
            inbox.zoom = zoom
            inbox.redraw()

    def _close_jump_bar(self, channel: str) -> None:
        if self._jump_bar is not None:
            self._jump_bar.remove()
            self._jump_bar = None
        self._zoom_inbox(("", ""))
        self._grove_chose(channel)

    async def on_event(self, event: events.Event) -> None:
        """While the jump bar is open it takes each key first, here, where keys and the mouse
        arrive in order: one it doesn't take, and the mouse, close it and go on as usual.
        """
        if isinstance(event, events.InputEvent):
            self._input_at = time.monotonic()
        bar = self._jump_bar
        if bar is not None and isinstance(event, events.InputEvent) and not event.is_forwarded:
            if isinstance(event, events.Key):
                taken, chosen = bar.take(jump_bar.key_name(event))
                if chosen is not None:
                    self._close_jump_bar(chosen)
                elif taken:
                    self._zoom_inbox(bar.zoom)
                if taken:
                    return
            elif isinstance(
                event, events.MouseDown | events.MouseScrollDown | events.MouseScrollUp
            ):
                self._close_jump_bar("")
        await super().on_event(event)

    def action_patch_claude(self) -> None:
        """Patch Claude Code binary for faster notifications."""
        if self._claude_binary and self._claude_patch_status == "unpatched":
            self._claude_patch_status = claude_patch.apply(self, self._claude_binary)
            self._refresh_inbox()

    def action_flip_position(self) -> None:
        if self._scratch_mode:
            scratch = self.config.tmux_session
            position = flip_position(scratch.scratch_position)
            move_scratch(
                scratch.scratch_width if position == "left" else scratch.scratch_height, position
            )
            self.notify(f"Pane moved to the {position}")

    def action_save_scratch_size(self) -> None:
        if self._scratch_mode:
            position = current_position(self.config.tmux_session.scratch_position)
            save_current_size(position)
            self.notify("Pane width saved" if position == "left" else "Pane height saved")
            self._refresh_inbox()

    def _hide_scratch_pane(self) -> None:
        """Hide the scratch pane back to its holding session.

        Clears the pane state file so follow hooks become no-ops until
        the user re-opens with prefix+l (which rewrites the state file).
        """
        pane_id = os.environ.get("TMUX_PANE")
        if pane_id:
            _clear_state()
            _hide(pane_id)

    def _set_detached_channels(self, channels: set[str]) -> None:
        if (detached := frozenset(channels)) != self._detached_channels:
            self._detached_channels = detached
            if self._changes is not None:
                self._changes.mark()

    def _brief_local(self) -> bool:
        """Whether the brief shown stays here because its lemon's terminal can't come up."""
        pane = self._the(BriefPane)
        return bool(pane and pane.local)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if not self.is_running:
            return  # queued highlights can arrive after shutdown removes the tables

        inbox = self.query_one(InboxList)
        key = str(event.row_key.value) if event.row_key else ""
        active = inbox.other if inbox.other.has_focus else inbox.main
        if event.data_table is active:
            inbox.families.highlight(key)
        elif event.data_table.id not in {"main_table", "other_sources_table"}:
            inbox.families.highlight("")
        if event.data_table.id == "main_table":
            inbox.mark_header(key, self._content.card_width())
        self._refresh_resume_binding()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self._activate_row(event.data_table.id, event.row_key)

    def on_bar_clicked(self, event: bar_click.BarClicked) -> None:
        if self.config.tui.keybindings.grove:
            self.action_grove()

    def on_click_to_act_table_badge_clicked(self, event: ClickToActTable.BadgeClicked) -> None:
        """In attention mode, a header's status badge opens its group's block in the grove."""
        inbox = self._content.inbox
        header = inbox.headers.get(str(event.row_key.value))
        if header is not None and inbox.grove is not None:
            self.action_grove(inbox_keys.digits(inbox.grove).get(header.group.name, ""))

    def on_click_to_act_table_selected_row_clicked(
        self, event: ClickToActTable.SelectedRowClicked
    ) -> None:
        # Keep a click to stay in scratch only when this row still names the
        # pane behind it. An external jump can leave the cursor on another lemon.
        if not (
            event.data_table.id == "main_table"
            and not self._double_activate()
            and self.has_class("-input-active")
            and focus.is_behind_scratch(
                row_keys.notification(str(row_keys.key_id(event.row_key) or "")),
                os.environ.get("TMUX_PANE", ""),
            )
        ):
            self._activate_row(event.data_table.id, event.row_key)

    def _activate_row(self, table_id: str | None, row_key: RowKey | None) -> None:
        """Main table: switch to session. History table: resume session."""
        if table_id == "history_table":
            self._resume_session()
        elif table_id == "snoozed_table":
            self._content.snoozed.wake()
        elif table_id == "main_table" and row_key is not None:
            if (group_id := sections.group_id(str(row_key.value))) is not None:
                inbox_groups.toggle_group(self._content.inbox, group_id)
            elif embedded := self._content.inbox.main.named(row_key):
                self._show_embedded(embedded.id)
            elif notification := row_keys.notification(str(row_keys.key_id(row_key) or "")):
                self._activate_lemon(notification)
        elif table_id == "elsewhere_table":
            table = self._content.elsewhere
            if (found := table.named(row_key)) is None:
                return

            if self._search_mode:
                found.open()
            else:
                self._show_embedded(found.id)
            self._opened_elsewhere(True)
        elif table_id == "other_sources_table" and row_key is not None:
            # another terminal's sessions aren't switched to from here, but a lemon item
            # there opens whatever it names, on this machine
            notification = row_keys.notification(str(row_keys.key_id(row_key) or ""))
            if notification is not None and lemon_items.is_item(notification):
                self._activate_lemon(notification)

    def _show_embedded(self, channel: str) -> None:
        if problem := self._content.elsewhere.elsewhere.show(channel):
            self.notify(problem, severity="warning")

    def on_elsewhere_table_look(self, event: ElsewhereTable.Look) -> None:
        show = self._content.elsewhere.elsewhere
        screen = event.found.look() if self._search_mode else show.look_at(event.found.id)
        if screen is not None:
            self.push_screen(screen, self._opened_elsewhere)

    def on_elsewhere_table_remove(self, event: ElsewhereTable.Remove) -> None:
        if self._search_mode:
            return

        found = event.found

        def removed(said: str) -> None:
            self.notify(said)
            self._refresh_inbox()

        off_loop.run(
            self, lambda: kept.remove({found.by.id}, {found.channel}), removed, self.notify
        )

    def _opened_elsewhere(self, opened: bool | None) -> None:
        if opened and self._search_mode and self.config.inbox.close_search_on_switch:
            self._stop_search()


def main() -> None:
    set_terminal_title("lma")
    app = LemonaidApp()
    app.run()
