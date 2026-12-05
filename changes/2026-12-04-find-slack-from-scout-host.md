# Patch

`lemonaid watch slack --once <url>` no longer fails with "No such file or directory: 'lemonaid-slack'" when it runs inside the scout host (the one background process that runs every lemon's watchers) and that process's PATH lacks `~/.local/bin`. A plugin or watch-source command is now also looked for in the user's tool bin directory (`~/.local/bin`, or `XDG_BIN_HOME`).
