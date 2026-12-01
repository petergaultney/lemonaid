# Minor

`lemonaid lemon open-beside <lemon> -- <command>` runs a command in a new tmux window after the lemon's own, or a new tab of its WezTerm window, and `--focus` brings it forward. `lemonaid lemon where <lemon>` prints where a lemon runs, and `lemonaid go --pane <pane> --instance <socket>` brings a tmux or WezTerm pane forward in your own terminal. `open-beside` and `go --pane` go through the front end, which gains `run_beside` and `focus`. An `[inbox.openers]` command can name the lemon a row is drawn under with `{under}`.
