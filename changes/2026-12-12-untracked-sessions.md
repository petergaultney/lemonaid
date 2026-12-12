# Minor

#### Added

- **A session can be started untracked, so it never shows as a lemon.** `lemon start --untracked` sets `LEMONAID_UNTRACKED=1`, which every Claude, Codex and OpenCode hook command honors by recording nothing: no inbox row, grove or stand entry, group, waiter or push scout.
- **`lemon untrack <channel>` stops tracking a lemon that is already running.** It deletes what lemonaid recorded of the lemon and keeps its hooks from recording it again; `lemon track <channel>` lifts the mark, but the deleted records stay deleted.
