# Minor

#### Added

- **`lemon restart --fresh` starts a Codex lemon on a new thread.** Use it when Codex can no longer load the lemon's thread, which is too big for its IPC frame cap. The lemon keeps its model and reasoning effort, and its brief if it has one.
- **`lemon doctor` reports a lemon whose pane shows an oversized thread.** It counts as unreachable and names the `--fresh` command to run.
