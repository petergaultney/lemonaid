# Patch

#### Fixed

- **A `codex exec` run gets no inbox row of its own.** A lemon that ran `codex exec` in its pane used to get a second row for that one-shot thread, with no brief and the folder's name. lemonaid now skips it, as it skips a `claude -p` run and a Codex subagent. A `codex resume` that opens such a thread in a terminal still gets its row.
