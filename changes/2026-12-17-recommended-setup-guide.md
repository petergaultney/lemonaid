# Minor

#### Added

- **Ask any lemon to "check my lemonaid setup".** `lemonaid for-lemons setup` prints our recommended settings for tmux, the inbox and Claude, and how to go through them with you. The lemon writes down each answer, so after an upgrade it brings up only what is new or missing. See [docs/setup.md](../docs/setup.md).
- The setup lemon that `lemonaid bootstrap` starts goes through it too, starting with the status line and each lemon's name on its tab.

#### Changed

- **The grove's popup fills the whole window by default.** For the old 3-cell border of space, set `popup_margin = 3` under `[tmux-session]`. A tmux key that already opens the grove can still use the old size, so replace it with what `lemonaid tmux popup grove --binding KEY` prints now.
