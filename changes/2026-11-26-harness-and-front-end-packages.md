# Patch

#### Changed

- **Harness and terminal code moved into `lemonaid.harness` and `lemonaid.front_end`.** Commands, config keys and hooks are unchanged; anything importing `lemonaid.claude`, `lemonaid.tmux` and the like imports from the new packages. `lemonaid hooks install` writes the same hooks as before, so there is nothing to reinstall.
