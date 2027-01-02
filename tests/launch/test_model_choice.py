import pytest

from lemonaid.launch import claude_launch, codex_launch
from lemonaid.launch.model_choice import applied

_CLAUDE, _CODEX = claude_launch.LAUNCH, codex_launch.LAUNCH


@pytest.mark.parametrize(
    ("setting", "args", "expected"),
    [
        (_CLAUDE.model, ["--remote-control"], ["--model", "new", "--remote-control"]),
        (_CLAUDE.model, ["--model", "old", "-p"], ["--model", "new", "-p"]),
        (_CLAUDE.model, ["--model=old", "-p"], ["--model", "new", "-p"]),
        (_CLAUDE.model, ["-p", "--", "--model"], ["--model", "new", "-p", "--", "--model"]),
        (_CLAUDE.effort, ["--effort", "low"], ["--effort", "new"]),
        (_CODEX.model, ["-m", "old", "-c", 'model="old"'], ["--model", "new"]),
        (_CODEX.model, ["-mold", "-cmodel=old"], ["--model", "new"]),
        (
            _CODEX.effort,
            [
                "-c",
                'model_reasoning_effort="low"',
                "-c",
                "other=1",
                "--config=model_reasoning_effort=low",
            ],
            ["-c", 'model_reasoning_effort="new"', "-c", "other=1"],
        ),
    ],
)
def test_a_choice_replaces_every_spelling_of_the_preset_s_own(setting, args, expected):
    assert applied(args, setting, "new") == expected


def test_no_choice_keeps_the_args():
    assert applied(["-m", "old"], _CODEX.model, "") == ["-m", "old"]
