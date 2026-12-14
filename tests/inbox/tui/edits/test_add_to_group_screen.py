"""The `+` picker's screen, driven by keys: Tab shows inactive groups, and the divider can't be picked."""

import asyncio

from textual.app import App
from textual.widgets import Label, OptionList

from lemonaid.inbox.tui.edits import add_to_group_picker


def _run(steps, drawn=("Relay", "Review"), inactive=("metrics", "explore"), show=False):
    """Run *steps* on the screen; returns (what it dismissed with, its show_inactive, steps' result).

    What it dismissed with is a list: empty when it didn't close.
    """

    async def go():
        chosen: list[str | None] = []
        screen = add_to_group_picker.AddToGroupScreen("Add lemon to a group", drawn, inactive, show)
        app = App()
        async with app.run_test(size=(100, 40)) as pilot:
            app.push_screen(screen, chosen.append)
            await pilot.pause()
            seen = await steps(screen, pilot)
            await pilot.pause()
        return chosen, screen.show_inactive, seen

    return asyncio.run(go())


def _listed(screen) -> list[str]:
    options = screen.query_one("#group-options", OptionList)
    return [str(options.get_option_at_index(i).prompt) for i in range(options.option_count)]


def _hint(screen) -> str:
    return str(screen.query_one(".hint", Label).render())


def test_tab_shows_and_hides_the_inactive_groups():
    async def steps(screen, pilot):
        seen = [(_listed(screen), _hint(screen))]
        await pilot.press("tab")
        seen.append((_listed(screen), _hint(screen)))
        await pilot.press("tab")
        seen.append((_listed(screen), _hint(screen)))
        return seen

    _, shown, (off, on, off_again) = _run(steps)

    assert off[0] == ["Relay", "Review"]
    assert "Tab shows 2 inactive groups" in off[1]
    assert on[0] == [
        "Relay",
        "Review",
        "── inactive ──",
        "metrics (inactive)",
        "explore (inactive)",
    ]
    assert "Tab hides inactive groups" in on[1]
    assert off_again == off
    assert shown is False


def test_one_inactive_group_is_counted_in_the_singular():
    async def steps(screen, pilot):
        return _hint(screen)

    *_, hint = _run(steps, inactive=("metrics",))

    assert hint.splitlines()[0] == "Tab shows 1 inactive group"


def test_tab_does_nothing_without_inactive_groups():
    async def steps(screen, pilot):
        await pilot.press("tab")
        return _listed(screen), _hint(screen)

    _, shown, (listed, hint) = _run(steps, inactive=())

    assert listed == ["Relay", "Review"]
    assert "Tab" not in hint
    assert shown is False


def test_tab_keeps_the_typed_text():
    async def steps(screen, pilot):
        await pilot.press(*"re", "tab")
        return _listed(screen)

    *_, listed = _run(steps)

    assert listed == ["Relay", "Review", "── inactive ──", "explore (inactive)", "New group: re"]


def test_enter_on_an_inactive_line_takes_its_name_and_keeps_inactive_shown():
    async def steps(screen, pilot):
        await pilot.press("tab", "down", "down", "enter")

    picked, shown, _ = _run(steps)

    assert picked == ["metrics"]
    assert shown is True


def test_up_and_down_step_over_the_divider():
    async def steps(screen, pilot):
        options = screen.query_one("#group-options", OptionList)
        seen = []
        for key in ["down", "down", "up", "up", "up"]:
            await pilot.press(key)
            seen.append(options.highlighted)
        return seen

    *_, seen = _run(steps, show=True)

    # 0 Relay, 1 Review, 2 divider, 3 metrics, 4 explore
    assert seen == [1, 3, 1, 0, 4]


def test_with_no_drawn_groups_enter_takes_the_first_inactive_one():
    async def steps(screen, pilot):
        await pilot.press("enter")

    picked, *_ = _run(steps, drawn=(), show=True)

    assert picked == ["metrics"]


def test_typing_an_inactive_groups_name_picks_it():
    async def steps(screen, pilot):
        await pilot.press(*"explore", "enter")

    picked, shown, _ = _run(steps)

    assert picked == ["explore"]
    assert shown is False


def test_escape_dismisses_with_none_and_keeps_whether_inactive_are_shown():
    async def steps(screen, pilot):
        await pilot.press("tab", "escape")

    picked, shown, _ = _run(steps)

    assert picked == [None]
    assert shown is True
