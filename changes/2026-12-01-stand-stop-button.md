# Minor

#### Added

- **A lemon's stand page has a stop button while the lemon is mid-turn.** A second tap within a few seconds interrupts the turn: one Escape into a Claude or Codex lemon's tmux pane, or `chat.abort` for an OpenClaw session.

#### Fixed

- **A Claude lemon stopped with Escape no longer shows as mid-turn.** Its turn ends with a note of the interrupt rather than the entry lemonaid looked for, so the inbox and the stand showed it working for up to 20 minutes.
