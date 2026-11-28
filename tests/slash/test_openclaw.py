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
        "includeArgs": True,
        "agentId": "ada",
    }
    assert openclaw.ask("main") == {"sessionKey": "main", "includeArgs": True}
