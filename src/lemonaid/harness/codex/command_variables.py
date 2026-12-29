"""What Codex 0.180.0 sets for a thread's commands, from its `core/src`: `exec_env.rs`,
`spawn.rs` and `unified_exec/process_manager.rs`."""

import types

SESSION = "CODEX_THREAD_ID"
SANDBOX = "CODEX_SANDBOX"  # only on macOS; on Linux what a command starts ends with it

OWN = frozenset(
    {
        SESSION,
        SANDBOX,
        "CODEX_APPLY_PATCH_PRESERVE_LINE_ENDINGS",
        "CODEX_CI",
        "CODEX_PERMISSION_PROFILE",
        "CODEX_SANDBOX_NETWORK_DISABLED",
        "CODEX_SESSION_ID",
        "CODEX_TOOL_CALL_ID",
        "CODEX_VERSION",
    }
)

SHARED: types.MappingProxyType[str, str] = types.MappingProxyType({})

# It sets LANG and LC_CTYPE to C.UTF-8 too. Those are left out, since with no locale at all a
# program doesn't write UTF-8. LC_ALL would override the locale a shell's startup files set.
SETTINGS = types.MappingProxyType(
    {
        "COLORTERM": "",
        "GH_PAGER": "cat",
        "GIT_PAGER": "cat",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "PAGER": "cat",
        "TERM": "dumb",
    }
)
