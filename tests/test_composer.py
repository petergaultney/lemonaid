"""Reading what is typed in a harness's composer, and telling it from a dialog or a past prompt."""

import pytest

from lemonaid.front_end import composer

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
        pytest.param("$ \n", None, id="shell"),
    ],
)
def test_draft(screen, draft):
    assert composer.draft(screen) == draft
