"""A lemon's tab label, filled in from the `[tmux-window] lemon_label` template."""

import pytest

from lemonaid.config import LEMON_LABEL_FIELDS
from lemonaid.front_end.tmux import lemon_label
from lemonaid.front_end.tmux.pane_lemons import Lemon
from lemonaid.window_status import get_color

_LEMON = Lemon("HandySpell", "wordybin-tab-labels", "claude-opus-5-5", "🦊")


@pytest.mark.parametrize(
    ("template", "text"),
    [
        ("{name}", "HandySpell"),
        ("{slug}", "wordybin-tab-labels"),
        ("{model}", "claude-opus-5-5"),
        ("{model_short}", "Opus 5.5"),
        ("{emoji}", "🦊"),
        ("{harness}", "codex"),
        ("🍋 {name} ({model_short})", "🍋 HandySpell (Opus 5.5)"),
    ],
)
def test_each_field_is_filled_from_the_lemon_and_its_harness(template, text):
    assert lemon_label.render(template, _LEMON, "codex") == text


def test_render_fills_every_field_the_config_allows():
    template = "|".join(f"{{{field}}}" for field in LEMON_LABEL_FIELDS)

    assert lemon_label.render(template, _LEMON, "claude") == (
        "HandySpell|wordybin-tab-labels|claude-opus-5-5|Opus 5.5|🦊|claude"
    )


def test_a_missing_model_or_emoji_is_empty():
    lemon = Lemon("HandySpell", "tab-labels", "", "")

    assert lemon_label.render("🍋 {name} ({model_short}) {model}{emoji}", lemon, "claude") == (
        "🍋 HandySpell () "
    )


def test_a_model_with_no_known_short_name_has_an_empty_short_name():
    lemon = Lemon("HandySpell", "tab-labels", "some-future-model", "")

    assert lemon_label.render("{name} {model_short}|{model}", lemon, "claude") == (
        "HandySpell |some-future-model"
    )


def test_a_hash_in_a_value_is_doubled_and_one_in_the_template_is_kept():
    lemon = Lemon("Hash#Tag", "a#[bold]b", "", "")

    assert lemon_label.render("#[bold]{name} {slug}", lemon, "claude") == (
        "#[bold]Hash##Tag a##[bold]b"
    )


def test_a_format_spec_cuts_a_value_before_its_hashes_are_doubled():
    lemon = Lemon("HandySpell", "ab#de#gh", "", "")

    assert lemon_label.render("{slug:.3}", lemon, "claude") == "ab##"
    assert lemon_label.render("{name:>12}|", lemon, "claude") == "  HandySpell|"


def test_a_lemon_with_no_name_renders_nothing_and_does_not_raise():
    nameless = Lemon("", "", "", "")

    assert lemon_label.render("{name}", nameless, "claude") is None
    assert lemon_label.render("{name}{slug}{model}{model_short}{emoji}", nameless, "") is None


def test_a_label_that_renders_blank_is_none():
    lemon = Lemon("HandySpell", "tab-labels", "", "")

    assert lemon_label.render("{emoji}", lemon, "claude") is None
    assert lemon_label.render("  {emoji}  ", lemon, "claude") is None
    assert lemon_label.label("{emoji}", lemon, "claude") is None


def test_a_template_that_fails_to_format_renders_nothing_instead_of_raising():
    # The config refuses this one; render must still fall back if one gets through.
    assert lemon_label.render("{name:{slug}}", _LEMON, "claude") is None
    assert lemon_label.render("{nope}", _LEMON, "claude") is None
    assert lemon_label.render("{name.nope}", _LEMON, "claude") is None


def test_a_line_break_in_a_value_becomes_a_space():
    lemon = Lemon("HandySpell", "tab-labels", "", "🦊\n")

    assert lemon_label.render("{emoji}{name}", lemon, "claude") == "🦊 HandySpell"


def test_the_label_is_colored_by_the_lemons_name():
    color = get_color("HandySpell")

    assert lemon_label.label("🍋 {name}", _LEMON, "claude") == (
        f"#[fg={color}]🍋 HandySpell#[fg=default]"
    )
