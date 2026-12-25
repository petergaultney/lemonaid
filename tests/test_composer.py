"""Reading what is typed in a harness's composer, and telling it from a dialog or a past prompt."""

import pytest

from lemonaid.front_end import composer
from lemonaid.messages import autoresume_tmux

_RULE = "\x1b[38;5;244m────────\x1b[39m"
_STATUS = "  <11:49:01 59.9s>\n  ⏵⏵ auto mode on\n"


def _claude(*composer_lines: str) -> str:
    return "⏺ Done.\n\n" + _RULE + "\n" + "\n".join(composer_lines) + "\n" + _RULE + "\n" + _STATUS


def _codex(*composer_lines: str) -> str:
    return (
        "\x1b[1;2m\u203a \x1b[0mmail from a lemon\n\n"
        + "\n".join(composer_lines)
        + "\n\n  \x1b[2mgpt-5.5 high · ~/work\x1b[0m\n"
    )


def _ruled_codex(*composer_lines: str) -> str:
    return (
        "\u2022 Done.\n\n"
        + _RULE
        + "\n"
        + "\n".join(composer_lines)
        + "\n"
        + _RULE
        + "\n  ~/work \u00b7 branch \u00b7 GPT-6\n  \u2190 for agents\n"
    )


@pytest.mark.parametrize(
    ("screen", "draft"),
    [
        pytest.param(_claude("\u276f\xa0"), "", id="claude-empty"),
        pytest.param(_claude("\u276f\xa0\x1b[2mrun the tests\x1b[0m"), "", id="claude-suggestion"),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\x1b[38;5;153m/effort\x1b[39m medium"),
            "/effort medium",
            id="claude-draft",
        ),
        pytest.param(
            _claude("\u276f\xa0first line", "  ", "  third line"),
            "first line\n\nthird line",
            id="claude-lines",
        ),
        pytest.param(
            "\u276f an earlier prompt\n\n⏺ A long answer\n  that goes on\n\n"
            + _claude("\u276f\xa0"),
            "",
            id="claude-past-prompt-above",
        ),
        pytest.param(_codex("\x1b[1m\u203a\x1b[0m \x1b[2mAsk Codex\x1b[0m"), "", id="codex-empty"),
        pytest.param(
            _codex("\x1b[1m\u203a\x1b[0m half a draft", "  and more"),
            "half a draft\nand more",
            id="codex-draft",
        ),
        pytest.param(
            "Do you want to proceed?\n\u276f 1. Yes\n  2. No\n\nEsc to cancel\n", None, id="dialog"
        ),
        pytest.param(
            "\u203a a past prompt\n\n" + "\n".join(f"answer line {i}" for i in range(8)) + "\n",
            None,
            id="past-prompt-only",
        ),
        pytest.param(
            "Is this a project you trust?\n\n \u276f No, exit\n   Yes, I trust this folder\n\n"
            " Enter to confirm · Esc to cancel\n",
            None,
            id="unnumbered-choices",
        ),
        pytest.param(
            "\u203a \n  \n  keep this text\n\n  model footer\n",
            "keep this text",
            id="codex-draft-after-blank-lines",
        ),
        pytest.param(
            _codex("\x1b[1m\u203a\x1b[0m first", "  ", "  third"),
            "first\n\nthird",
            id="codex-draft-with-a-blank-line",
        ),
        pytest.param("\u203a half a draft\n  more text\n", None, id="codex-no-footer-gap"),
        pytest.param(
            _claude("\u276f\xa01. Review the parser", "  2. Check the API"),
            "1. Review the parser\n2. Check the API",
            id="claude-numbered-draft",
        ),
        pytest.param(
            "\u2500\u2500\n\u276f\xa0half a draft\n  status\n", None, id="claude-no-rule-below"
        ),
        pytest.param("\u203a 1. Yes\n  2. No\n", None, id="codex-numbered-choice"),
        pytest.param(_ruled_codex("\u203a \x1b[2mAsk Codex\x1b[0m"), "", id="codex-ruled-empty"),
        pytest.param(
            _ruled_codex("\u203a half a draft", "  and more"),
            "half a draft\nand more",
            id="codex-ruled-draft",
        ),
        pytest.param(
            "\u2500" * 8 + "\n\u203a \n  \u2500 draft\n" + "\u2500" * 8 + "\n  footer\n",
            "\u2500 draft",
            id="codex-ruled-draft-starting-with-a-rule-character",
        ),
        pytest.param(
            "\u2500" * 8
            + "\n\u203a top\n  "
            + "\u2500" * 8
            + "\n  bottom\n"
            + "\u2500" * 8
            + "\n  footer\n",
            "top\n" + "\u2500" * 8 + "\nbottom",
            id="codex-ruled-draft-with-a-pasted-separator",
        ),
        pytest.param(
            "\u2500\u2500\n\u203a 1. Yes\n\u2500\u2500\n  2. No\n", None, id="codex-ruled-choice"
        ),
        pytest.param("$ \n", None, id="shell"),
    ],
)
def test_draft(screen, draft):
    assert composer.draft(screen) == draft


@pytest.mark.parametrize(
    "over",
    [
        "\u2500\u2500\u2500 a title \u2500",
        " Find why the phone app's icon looks different from the one on the wor\u2026 \u2500",
    ],
)
def test_a_session_title_in_the_rule_over_claudes_composer_hides_nothing(over):
    below = f"{_RULE}\n{_STATUS}"

    assert composer.draft(f"\u23fa Done.\n\n{over}\n\u276f\xa0\n{below}") == ""
    assert composer.draft(f"\u23fa Done.\n\n{over}\n\u276f\xa0half a tho\n{below}") == "half a tho"
    assert composer.draft(f"\u23fa Done.\n\nplain text\n\u276f\xa0\n{below}") is None


@pytest.mark.parametrize("pasted", ["  title \u2500", "  \u2500\u2500\u2500\u2500"])
def test_a_screen_pasted_into_claudes_draft_does_not_make_it_look_empty(pasted):
    screen = _claude("\u276f\xa0please review this capture", pasted, "  \u276f\xa0")

    assert composer.draft(screen) is None
    assert not autoresume_tmux.ready_for_input(screen)


def test_a_dialog_over_a_composer_with_a_long_title_still_takes_the_keys():
    dialog = "  Select model\n  \u276f 1. Opus 5.6\n  Enter to set \u00b7 esc to cancel\n"
    titled = f" A title as wide as the terminal\u2026 \u2500\n\u276f\xa0\n{_RULE}\n{_STATUS}"

    assert not autoresume_tmux.ready_for_input(dialog + titled)
    assert autoresume_tmux.ready_for_input(titled)
