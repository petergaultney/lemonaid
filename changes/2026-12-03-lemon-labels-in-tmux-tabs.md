# Minor

#### Added

- **`[tmux-window] lemon_label` labels the tmux tab of a Claude or Codex lemon from a template**, such as `"🍋 {name} ({model_short})"`, with the lemon's name, slug, model, short model name, emoji and harness. A lemon with no brief keeps its usual label. After its brief is attached, the label shows the next time you switch windows or a window's active pane changes its title, path or command, not at once. See "Lemon labels" in `docs/tmux.md`.
