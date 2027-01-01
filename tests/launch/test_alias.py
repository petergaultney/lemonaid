import pytest

from lemonaid import launch_config
from lemonaid.config import get_config_path
from lemonaid.launch import alias, claude_launch, codex_hosted, codex_launch


def _aliases_config(text: str) -> None:
    get_config_path().write_text(f"[launch.aliases]\n{text}\n")


def test_an_aliased_program_launches_its_harness(tmp_path):
    _aliases_config('claude-opus = "claude"\nmy-codex = "codex"')

    assert alias.program_name("/usr/local/bin/claude-opus") == "claude"
    assert claude_launch._runs("claude-opus", tmp_path)
    assert codex_launch._runs("my-codex", tmp_path)
    assert not codex_launch._runs("claude-opus", tmp_path)


def test_an_unaliased_program_keeps_its_own_name(tmp_path):
    assert alias.program_name("/usr/bin/codex") == "codex"
    assert not claude_launch._runs("codex", tmp_path)


def test_an_aliased_codex_is_unclaimable_without_daemon_flag():
    _aliases_config('my-codex = "codex"')

    assert codex_launch._unclaimable("my-codex --model x")
    assert not codex_launch._unclaimable("my-codex --no-daemon")


@pytest.mark.parametrize(
    "raw",
    [
        {"claude": "codex"},
        {"my/agent": "claude"},
        {"  ": "claude"},
        {"my-agent": "openclaw"},
        {"openclaw": "claude"},
        {"my-agent": 1},
    ],
)
def test_an_invalid_alias_is_refused(raw):
    with pytest.raises(ValueError, match=r"\[launch\.aliases\]"):
        launch_config.parse({"aliases": raw})


def test_a_valid_alias_is_parsed():
    settings = launch_config.parse({"aliases": {"claude-opus": "claude"}})

    assert settings.aliases == {"claude-opus": "claude"}


def test_an_aliased_codex_starts_only_at_the_program_position(tmp_path):
    _aliases_config('fast = "codex"')

    assert codex_hosted.address("env -u VAR fast --remote unix://") == "unix://"
    assert codex_hosted.address("other --profile fast --remote unix://") == ""
