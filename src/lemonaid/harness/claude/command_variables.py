"""What Claude Code 2.1.358 sets for a session's Bash commands and hooks."""

import types

SESSION = "CLAUDE_CODE_SESSION_ID"
SANDBOX = "SANDBOX_RUNTIME"

OWN = frozenset(
    {
        SESSION,
        SANDBOX,
        "CLAUDECODE",
        "CLAUDE_CODE_CHILD_NOTES_DIR",
        "CLAUDE_CODE_CHILD_SESSION",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_EXECPATH",
        "CLAUDE_CODE_MESSAGING_SOCKET",
        "CLAUDE_CODE_MESSAGING_TOKEN",
        "CLAUDE_CODE_SESSION_ATTENDED",
        "CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS",
        "CLAUDE_EFFORT",
        "CLAUDE_ENV_FILE",
        "CLAUDE_PID",
        "CLAUDE_PLUGIN_DATA",
        "CLAUDE_PLUGIN_ROOT",
        "CLAUDE_PROJECT_DIR",
    }
)

SHARED = types.MappingProxyType({"AI_AGENT": "claude-code"})  # claude-code_<version>_agent

SETTINGS = types.MappingProxyType(
    {
        "COREPACK_ENABLE_AUTO_PIN": "0",
        "GIT_EDITOR": "true",
        "NoDefaultCurrentDirectoryInExePath": "1",
    }
)
