# Minor

#### Added

- **`lemonaid lemon open-beside <lemon> -- <command>` runs a command beside a lemon** ([docs/open-beside.md](../docs/open-beside.md)). It opens a new tmux window right after the lemon's own, in its session, or a new tab in its WezTerm window, in the lemon's directory unless `--cwd` names another; `--focus` brings it forward when you run it from the same tmux server or WezTerm instance. WezTerm makes the new tab active in its window.
- **`lemonaid go --pane <pane> --instance <socket>` brings a tmux or WezTerm pane forward** in your own terminal, and refuses a pane on another tmux server or WezTerm instance ([docs/go.md](../docs/go.md)).
- **`lemonaid lemon where <lemon> [--json]` prints where a lemon runs**: its front end, instance, workspace, window, pane and tty, as lemonaid last recorded them.
- **An `[inbox.openers]` command can use `{under}`**, the lemon the row is drawn under, beside `{path}` ([docs/config.md](../docs/config.md)).
