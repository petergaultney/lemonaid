"""A brief's identity drawn in the inbox card's colours."""

import dataclasses
from pathlib import Path

from lemonaid import status_registry
from lemonaid.brief import render, target
from lemonaid.inbox.tui import utils
from lemonaid.inbox.tui.briefs import brief_detail

_FILLS = {s.name: s.fill for s in status_registry.DEFAULTS}

_LEMON = target.Identity(
    name="author",
    backend="Claude",
    model="Opus 5.5",
    provider="anthropic",
    tmux_session="work",
    tmux_window="2",
    directory="~/work",
    branch="feat/x",
)


def _section(state: str, prs: tuple[tuple[str, str], ...] = ()) -> render.Section:
    return render.Section(_LEMON, "Task", state, state, prs, Path("/b.md"), 0, "")


def _styles(text, fragment: str) -> set[str]:
    start = text.plain.index(fragment)
    return {str(span.style) for span in text.spans if span.start <= start < span.end and span.style}


def test_header_has_the_cards_fields_in_the_cards_colors():
    text = brief_detail.header(_section("working", (("#74", "merged"),)), False, 0, 60)
    lines = text.plain.split("\n")

    assert lines[0].startswith(f"{utils.HERE_BAR} author") and lines[0].endswith("Opus 5.5")
    assert len(lines[0]) == 60
    assert lines[1] == f"{utils.HERE_BAR} work:2 · feat/x · ~/work"
    assert lines[2:5] == [f"{utils.HERE_BAR} ", f"{utils.HERE_BAR} Task", f"{utils.HERE_BAR} "]
    assert lines[5] == f"{utils.HERE_BAR} working · updated just now · #74 merged"
    assert any(utils.FIELD_STYLES["name"] in s for s in _styles(text, "author"))
    assert utils.FIELD_STYLES["cwd"] in _styles(text, "~/work")
    assert utils.FIELD_STYLES["branch"] in _styles(text, "feat/x")
    assert "magenta" in _styles(text, "#74 merged")


def test_project_colors_make_brief_age_neutral_but_keep_held_status_color():
    section = dataclasses.replace(_section("working"), held="blocked")
    text = brief_detail.header(section, False, 3600, 60, neutral_timing=True)
    assert utils.ATTENTION_COLOR in " ".join(_styles(text, "blocked"))
    assert "bright_black" in _styles(text, "updated 1h ago")


def test_the_project_leads_the_card_above_the_name():
    section = dataclasses.replace(_section("blocked"), project="my-monorepo: apps/web")
    text = brief_detail.header(section, False, 0, 60)
    lines = text.plain.split("\n")

    assert lines[0] == f"{utils.HERE_BAR} my-monorepo: apps/web"
    assert lines[1].startswith(f"{utils.HERE_BAR} author")
    assert len(lines) == 7
    assert utils.ATTENTION_COLOR not in " ".join(_styles(text, "my-monorepo"))


def test_the_task_lemon_id_and_parent_come_before_the_status():
    section = dataclasses.replace(
        _section("blocked"),
        title="Manage the plan (briefs, messaging)",
        lemon_id="plan-manager.BlessBar",
        parent="control-center.LemonAce",
        parent_name="Real HQ",
    )
    lines = brief_detail.header(section, False, 0, 60).plain.split("\n")

    assert lines[2:] == [
        f"{utils.HERE_BAR} ",
        f"{utils.HERE_BAR} Manage the plan (briefs, messaging)",
        f"{utils.HERE_BAR} Brief-ID: plan-manager.BlessBar",
        f"{utils.HERE_BAR} Parent: Real HQ (control-center.LemonAce)",
        f"{utils.HERE_BAR} ",
        f"{utils.HERE_BAR} blocked · updated just now",
    ]


def test_a_compact_card_wraps_its_lemon_id_and_parent_on_one_line_rather_than_cutting_it():
    section = dataclasses.replace(
        _section("waiting"),
        lemon_id="review-lemonaid-184.PauseOld",
        parent="lemon-ids.EqualRib",
        compact=True,
    )
    lines = brief_detail.header(section, True, 0, 40).plain.split("\n")

    assert " ".join(line.removeprefix(f"{utils.HERE_BAR} ").strip() for line in lines[3:-1]) == (
        "Brief-ID: review-lemonaid-184.PauseOld · Parent: lemon-ids.EqualRib"
    )
    assert all(len(line) <= 40 for line in lines)


def test_blocked_fills_the_headline_like_a_blocked_card():
    text = brief_detail.header(_section("blocked"), True, 0, 40)

    assert any(utils.ATTENTION_COLOR in s for s in _styles(text, "author"))
    assert text.plain.split("\n")[1].startswith(f"{utils.HERE_BAR} w2 · ")


def test_midturn_blocked_status_keeps_its_yellow_color_without_a_blocked_headline():
    section = dataclasses.replace(_section("working"), held="blocked")
    text = brief_detail.header(section, False, 0, 40)

    assert text.plain.split("\n")[-1].startswith(f"{utils.HERE_BAR} blocked ·")
    assert any(utils.ATTENTION_COLOR in style for style in _styles(text, "blocked"))
    assert not any(utils.ATTENTION_COLOR in style for style in _styles(text, "author"))


def test_the_session_bar_spans_the_width():
    assert brief_detail.session_bar("# work · 2 lemons", 30).plain == "work · 2 lemons".center(30)


def test_merge_and_alert_fill_the_headline_green_and_red():
    assert any(
        _FILLS["merge"] in s
        for s in _styles(brief_detail.header(_section("merge"), True, 0, 40), "author")
    )
    assert any(
        _FILLS["alert"] in s
        for s in _styles(brief_detail.header(_section("alert"), True, 0, 40), "author")
    )


def test_review_fills_the_headline_brown():
    assert any(
        _FILLS["outside"] in s
        for s in _styles(brief_detail.header(_section("outside"), True, 0, 40), "author")
    )


def test_approve_fills_the_headline_purple():
    assert any(
        _FILLS["approve"] in s
        for s in _styles(brief_detail.header(_section("approve"), True, 0, 40), "author")
    )


def test_running_fills_the_headline_teal():
    assert any(
        _FILLS["running"] in s
        for s in _styles(brief_detail.header(_section("running"), True, 0, 40), "author")
    )
