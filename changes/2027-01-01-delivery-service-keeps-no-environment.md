# Patch

#### Fixed

- **The message delivery service no longer keeps the environment of the lemon whose `tell` started it.** It leaves out the variables Claude Code and Codex set for a command, such as `CODEX_THREAD_ID` and `NO_COLOR=1`, as the scout host does.
- **`tell` no longer starts that service from inside a harness's sandbox, where on macOS it could deliver nothing and kept a working one from starting.** A busy Codex lemon gets the message once its turn ends, and `tell` says so.
