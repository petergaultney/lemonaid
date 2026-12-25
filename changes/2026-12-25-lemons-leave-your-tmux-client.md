# Minor

#### Changed

- **`place open` and `tmux new` run by a lemon no longer move your tmux client to the new session.** A lemon passes `--switch` when you ask to be taken there; your own commands switch as before, unless run through a lemon, such as with Claude Code's `!`.
