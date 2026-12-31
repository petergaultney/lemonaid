# Patch

#### Fixed

- **Inbox rows from WezTerm no longer stop the inbox watching your sessions when `wezterm` isn't installed or on the `PATH`.** One such row ended every pass early, so no session was marked read or showed its live activity, and the log filled with errors.
- **A `wezterm` that fails to list its panes no longer archives its sessions.** Lemonaid now leaves them until WezTerm answers, as it does for tmux.
