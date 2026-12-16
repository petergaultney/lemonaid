"""Lemonaid's OpenClaw integration.

`sessions` and `lemons` treat the gateway as a harness whose sessions are lemons. `watcher`,
`notify` and `utils` follow an OpenClaw TUI session's transcript file for the inbox.
"""

from . import agent_gone  # noqa: F401  (`openclaw.agent_gone`, for the callers that read it)
