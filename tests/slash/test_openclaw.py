import pytest

from lemonaid.harness.models import Model
from lemonaid.harness.openclaw import gateway
from lemonaid.slash import openclaw
from lemonaid.slash.entry import Command


def test_commands_are_the_typed_ones_with_their_arguments():
    found = openclaw.commands(
        {
            "commands": [
                {
                    "name": "skill",
                    "textAliases": ["/skill"],
                    "description": "Run a skill by name.",
                    "scope": "both",
                    "args": [{"name": "name", "required": True}, {"name": "input"}],
                },
                {
                    "name": "status",
                    "textAliases": ["/status"],
                    "description": "Show status.",
                    "scope": "text",
                },
                {"name": "pair", "description": "Pair a device.", "scope": "native"},
                {"name": "dreaming", "description": "Toggle dreaming.", "scope": "both"},
            ]
        }
    )

    assert found == [
        Command("/skill", "<name> [input]", "Run a skill by name."),
        Command("/status", "", "Show status."),
        Command("/dreaming", "", "Toggle dreaming."),
    ]


def test_ask_names_the_sessions_agent():
    assert openclaw.ask("agent:ada:dashboard:1") == {
        "sessionKey": "agent:ada:dashboard:1",
        "agentId": "ada",
    }
    assert openclaw.ask("main") == {"sessionKey": "main"}


_COMMANDS = {"commands": [{"name": "model", "scope": "both"}, {"name": "models", "scope": "both"}]}
_MODELS = {
    "models": [
        {"provider": "openai", "id": "gpt-6-sol", "name": "GPT-6 Sol", "alias": "sol"},
        {"provider": "anthropic", "id": "claude-opus-5-6", "name": "Claude Opus 5.6"},
        {"provider": "acme", "id": "a-1", "name": "A 1", "available": False},
    ]
}
_OFFERED = (
    Model("openai/gpt-6-sol", "GPT-6 Sol", "also sol"),
    Model("anthropic/claude-opus-5-6", "Claude Opus 5.6", ""),
)


@pytest.mark.parametrize("answers, offered", [(True, _OFFERED), (False, ())])
def test_the_model_command_offers_the_gateways_models_when_it_lists_them(
    monkeypatch, answers, offered
):
    def call(cli, method, params, timeout):
        if method == "commands.list":
            return _COMMANDS
        if not answers:
            raise OSError("no models")
        return _MODELS

    monkeypatch.setattr(gateway, "call", call)

    assert openclaw.read("agent:ada:main", "openclaw", 1) == [
        Command("/model", "", "", choices=offered),
        Command("/models", "", ""),
    ]
