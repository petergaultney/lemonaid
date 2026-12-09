# Minor

#### Added

- **The scout host sets the tmux window option `@lemonaid_lemon` to the lemon's name on each window whose tab shows a `[tmux-window] lemon_label`**, and unsets it on every other window. A status line that draws its own tabs through `#()` can use it to show lemonaid's label on lemon tabs only, such as `#{?@lemonaid_lemon,#{@lemonaid_label},#(my-window-status)}`. See "Lemon labels" in `docs/tmux.md`.
