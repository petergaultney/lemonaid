# Minor

#### Added

- **`pith editor open` opens a file no editor holds beside the lemon that wrote in it** ([docs/pith.md](../docs/pith.md)). For a file outside every editor's workspace, such as a brief or a review guide, it uses the editor in that lemon's terminal workspace, then the one in yours, and otherwise starts `$EDITOR` (else nvim) on the file beside the lemon through `lemonaid lemon open-beside`, so Enter on a reply row no longer falls back to the row's URI. An editor other than nvim opens with a warning, since only nvim has a pith client. Change the inbox opener to `editor = "pith editor open {path} --lemon {under} --focus"`, so Enter uses the row's own lemon.
- **Enter on a reply row opens the file beside the row's lemon**, in the editor in its tmux session or a new one there, and no editor elsewhere, since an editor whose workspace holds the file may be in any tmux session.
- **Enter on a reply row lands on the reply.** With no `--line`, `pith editor open` opens at the thread holding the lemon's latest unread reply, found in the editor's buffer, so a reply not yet saved counts.

#### Changed

- **`pith editor open --focus` brings the editor forward through `lemonaid go --pane`**; pith no longer runs tmux or WezTerm commands itself.
