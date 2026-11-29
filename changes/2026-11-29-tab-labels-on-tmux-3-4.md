# Patch

#### Fixed

- **Tab labels no longer stop updating on tmux 3.4.** The label client could start while its own pane was still writing, and tmux 3.4 then never answered it.
