# Patch

#### Fixed

- **A tmux server that a lemon's command starts no longer gives every pane that lemon's environment.** `lemon resume --recreate`, `place open` and `restore` leave out the variables Claude Code and Codex set for a command, such as `CLAUDECODE`, `CODEX_THREAD_ID` and `NO_COLOR=1`. The scout host and Codex's shared daemon start the same way. A tmux server or daemon that already runs keeps what it has until it restarts.
- **None of the three starts from inside a harness's sandbox.** On macOS it would stay in that sandbox, so a scout host started there could not reach GitHub for any lemon. The command says to run it outside the sandbox instead.
