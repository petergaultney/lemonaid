# Minor

#### Added

- **Enter on a reply row opens the file beside the row's lemon** ([docs/pith.md](../docs/pith.md)). With `--lemon`, which the inbox opener now passes, `pith editor open` uses the editor in that lemon's tmux session, and failing that starts `$EDITOR` (else nvim) on the file beside the lemon through `lemonaid lemon open-beside`; it tries no editor elsewhere, since an editor whose workspace holds the file may be in any tmux session. A brief or a review guide no longer falls back to the row's URI, which it still does when lemonaid can't open an editor beside the lemon. An editor other than nvim opens with a warning, since only nvim has a pith client. Change the inbox opener to `editor = "pith editor open {path} --lemon {under} --focus"`.
- **Without `--lemon`, `pith editor open` can start an editor too.** After the editor whose workspace holds the file, it tries the one beside the lemon whose reply in the file is unread, then yours, and failing all starts one beside that lemon.
- **Enter on a reply row lands on the reply.** With no `--line`, `pith editor open` opens at the thread holding the lemon's latest unread reply, found in the editor's buffer, so a reply not yet saved counts.

#### Changed

- **`pith editor open --focus` brings the editor forward through `lemonaid go --pane`**; pith no longer runs tmux or WezTerm commands itself.
