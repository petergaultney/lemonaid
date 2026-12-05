# Minor

#### Added

- **A rule pattern can wait for a command.** With `after_command`, a regex, a pattern matches a Claude or Codex lemon's final message only once its session has run a matching shell command, so a lemon talking about someone else's work isn't counted. `lemonaid rules replay` applies it too.
