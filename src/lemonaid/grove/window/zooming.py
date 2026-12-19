"""Filling the screen and back in a window without a title bar: a double-click on the page's top bar
does what the user's macOS setting says a title bar's double-click does, and cmd+shift+0 zooms.
What changes a window runs on the main thread.
"""

from typing import Any

from AppKit import (
    NSEvent,
    NSEventMaskKeyDown,
    NSEventModifierFlagCommand,
    NSEventModifierFlagDeviceIndependentFlagsMask,
    NSEventModifierFlagShift,
    NSUserDefaults,
)

_ZERO = 29  # the 0 key's code: its shifted character depends on the keyboard layout
_KEYS = NSEventModifierFlagCommand | NSEventModifierFlagShift


def title_bar_action() -> str:
    """System Settings' "Double-click a window's title bar to": "" when never set, which zooms."""
    return NSUserDefaults.standardUserDefaults().stringForKey_("AppleActionOnDoubleClick") or ""


def double_clicked(window: Any, action: str) -> None:
    """*action* as `title_bar_action` gives it."""
    if action == "Minimize":
        window.miniaturize_(None)
    elif action not in ("None", "Do Nothing"):
        window.zoom_(None)


def _seen(event: Any) -> Any:
    """*event* for the page, or None when it was cmd+shift+0, which zooms once however long it's
    held: a held key repeats."""
    mods = event.modifierFlags() & NSEventModifierFlagDeviceIndependentFlagsMask
    if event.keyCode() != _ZERO or mods != _KEYS or not event.window():
        return event

    if not event.isARepeat():
        event.window().zoom_(None)
    return None


def zoom_on_key() -> Any:
    """Zoom the window cmd+shift+0 was pressed in, before its page sees the key. The monitor this
    returns must be kept for as long as the key should work."""
    return NSEvent.addLocalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, _seen)
