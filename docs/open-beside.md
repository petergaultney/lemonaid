# Open a command beside a lemon

`lemonaid lemon open-beside` runs a command in the workspace a lemon runs in: a new
tmux window right after the lemon's own window, in its session, or a new tab of its
WezTerm window. A tool that acts for a lemon, such as an editor opening the file the
lemon wrote in, uses it to put that work next to the lemon without knowing which
terminal the lemon is in.

```bash
lemonaid lemon open-beside lemonaid-go.OzoneYes -- nvim notes.md
lemonaid lemon open-beside codex:019abcdef --focus --cwd ~/src/app -- nvim +12 app.py
```

The lemon is a Lemon-ID, channel, or attached brief name. Put the command after `--`;
no shell runs it. It runs in the lemon's recorded directory, or in `--cwd`. A tmux window
opens in the background; WezTerm makes a new tab the active one in its window, so a
WezTerm window showing the lemon switches to the new tab. The command prints where the
window is (`opened tmux window work:5`).

`--focus` then brings it forward in your own terminal, as `lemonaid go --pane` does
(see [go](go.md#a-pane-instead-of-a-lemon)). That works only from a pane of the same
tmux server or WezTerm instance; from anywhere else it isn't brought forward in your
terminal, and the command warns and still succeeds, since the window is open.

lemonaid finds the lemon's tmux pane by the pane identity its hooks record, as
`lemonaid go` does, so a lemon whose pane is gone, or one that has sent no notification
since its hooks were updated, gets no window. In WezTerm it needs the instance's socket
the hooks record (`$WEZTERM_UNIX_SOCKET`), since a pane ID names a pane only within one
instance. A lemon in cmux or an OpenClaw session is
refused: lemonaid records no workspace to open beside there.

## Where a lemon runs

`lemonaid lemon where <lemon>` prints the location lemonaid recorded for a lemon, so a
tool can tell whether something of its own runs near the lemon before opening a new
window:

```bash
$ lemonaid lemon where lemonaid-go.OzoneYes --json
{"front_end": "tmux", "instance": "/private/tmp/tmux-501/default", "workspace": "work", "slot": "4", "pane": "%12", "tty": "/dev/ttys012"}
```

`front_end` is `tmux`, `wezterm`, `cmux`, `plain` (a tty only), or empty when nothing is
recorded. `instance` is the tmux server's or WezTerm GUI's socket, `workspace` the tmux
session or WezTerm workspace, `slot` the tmux window index, and `pane` the tmux or
WezTerm pane ID. A field lemonaid has no value for is empty. The workspace is the one the
lemon's last notification recorded, so a tmux session renamed since shows its old name.

