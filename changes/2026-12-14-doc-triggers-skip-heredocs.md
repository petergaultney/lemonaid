# Patch

#### Fixed

- **A doc's `command` trigger no longer matches a heredoc's body or a comment, and a quoted separator no longer starts a new command.** lemonaid split a shell call at every newline and separator, so each line of a script piped in with `python3 - <<'EOF'` counted as a command, and a `;` inside `git commit -m '...'` started a new one. It now leaves heredoc bodies and `#` comments out, doesn't split inside quotes, `${...}` or `$((...))`, and searches the commands inside a `$(...)` on their own as well. The line that opens a heredoc is still searched.
