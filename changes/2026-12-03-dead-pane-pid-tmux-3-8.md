# Patch

#### Fixed

- **`lemon restart`, `lemon end` and brief recovery read a dead pane on tmux 3.8.** tmux 3.8 reports no process id for a dead pane. Restart and recovery failed with `invalid literal for int() with base 10: ''` once the old harness had exited, and `lemon end` left the pane open with the same message.
