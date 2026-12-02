# Patch

A live lemon whose tmux window moves to another session keeps its inbox row. The session watcher used to archive it as "pane gone" because the tty's session no longer matched the recorded one; it now keeps the row when the recorded pane id still holds the tty.
