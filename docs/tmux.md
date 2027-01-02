# tmux Integration

Lemonaid integrates with tmux to switch directly to the session and pane where a notification originated, and to navigate back to your previous location. It can also keep the inbox in a sidebar that follows you from window to window, and rebuild your lemons' sessions after a crash.

## Setup

Lemonaid automatically detects when notifications come from tmux and uses the tmux switch-handler. No configuration needed.

### tmux version

Lemonaid needs tmux 3.0 or later. It marks its scratch pane with a pane option
and installs its hooks as array options, and both arrived in 3.0.

Follow mode needs tmux 3.6 or later. The follow hook is a tmux format expression
that runs inside the server, and it uses the `#{!:...}` operator to ask whether
the pane is already in the window you switched to. tmux added that operator in
3.6. On an older tmux the term expands to nothing, the hook's condition is never
true, and the sidebar stays in the window it was in. `tmux -V` shows what you
have.

### tmux server setup

On macOS, check these server settings before relying on follow mode. A tmux
server inherits its open-file limit when it starts; panes and placeholders each
consume a pty. A server started with a 256-file limit can run out after enough
windows have been visited.

```bash
tmux_pid=$(tmux display-message -p '#{pid}')
lsof -p "$tmux_pid" | wc -l  # open files, including pane ptys
launchctl limit maxfiles    # soft and hard limits for new processes
```

If the soft `maxfiles` limit is 256, one working system LaunchDaemon is
`/Library/LaunchDaemons/limit.maxfiles.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>limit.maxfiles</string>
  <key>ProgramArguments</key>
  <array>
    <string>launchctl</string>
    <string>limit</string>
    <string>maxfiles</string>
    <string>65536</string>
    <string>200000</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
</dict>
</plist>
```

Install it as root, validate it with `plutil -lint`, and reboot. Confirm
`launchctl limit maxfiles` reports a soft limit of 65536 before starting a new
tmux server; an already-running server keeps its old limit. The
[Apple launchd job guide](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)
describes the plist keys.

Also check the tmux options:

```bash
tmux show-option -gv remain-on-exit
tmux show-option -gv renumber-windows
```

Both should be `off`. `remain-on-exit on` leaves dead panes behind when programs
finish (the lemonaid reaper removes its own session regardless);
`renumber-windows on` moves a reviewer out of window 4 when window 3 is
absent. Put these in `~/.tmux.conf` and reload it with
`tmux source-file ~/.tmux.conf`:

```tmux
set -g remain-on-exit off
set -g renumber-windows off
```

### Guarding the server from scripts

A tmux command alias can make the server refuse `kill-server`, whichever client asks: a lemon, a script it runs, or a test. The refused command prints why and exits 1, and the server keeps running. Add this line to `~/.tmux.conf`, and reload it with `tmux source-file ~/.tmux.conf` to guard the server you are in now:

```tmux
set -s 'command-alias[4242]' 'kill-server=display-message -p "this tmux server refuses kill-server. To use a server of your own, give every tmux command -L or -S: while TMUX is set, tmux ignores TMUX_TMPDIR." ; run-shell false'
```

To end a guarded server yourself, remove the alias first with `tmux set -su 'command-alias[4242]'`. lemonaid's demo and sandbox scripts do the same before ending their own servers, which read your tmux config, so keep the index 4242.

A script usually reaches your server by mistake like this: it sets `TMUX_TMPDIR` to get a private server, but it runs in one of your panes, where `TMUX` is set, and tmux uses the server `TMUX` names. A script that wants its own server should pass `-L` or `-S` to every tmux command, or unset `TMUX`.

The guard covers `kill-server` by its full name, however tmux is run: a script, a library, or tmux by its full path. It does not cover:

- `kill-session`, including killing every session, which also ends a server with `exit-empty` on (tmux's default).
- An abbreviation such as `tmux kill-ser`, which tmux matches to the command itself.
- A signal sent to the server's process, such as `pkill tmux`.
- A command that removes the alias, or another alias that runs `kill-server`.
- Sessions a script creates on your server before it fails.

### A server a lemon's command starts

tmux gives every pane the environment of the command that started the server. When no server runs and a lemon's `lemonaid lemon resume --recreate`, `lemonaid place open` or `lemonaid restore` starts one, lemonaid leaves out what belongs to that lemon: the variables its harness sets for commands, such as `CLAUDECODE` and `CODEX_THREAD_ID`, and settings such as `NO_COLOR=1` and `PAGER=cat` when they still have the harness's value. A variable the harness replaced comes back only from your shell's startup files. The same goes for the scout host, the message delivery service and Codex's shared daemon.

A process started inside a harness's sandbox stays in it on macOS, so there lemonaid starts none of these. The command says to run it outside the sandbox, except `tell`, whose message is already queued (see [messages](messages.md#delivery)). A scout host that already runs in one stops when it is asked to restart, and the command that asked starts another in its place.

### Add a back-navigation keybinding (optional but recommended)

Add to your `~/.tmux.conf`:

```tmux
# Lemonaid: toggle between current and previous location
bind-key p run-shell ' \
    target=$(lemonaid tmux swap "#{session_name}" "#{pane_id}"); \
    if [ -n "$target" ]; then \
        tmux switch-client -t "$(echo "$target" | cut -d"|" -f2)"; \
    fi'
```

This binds `prefix + p` to toggle between your current location and the previous one (ping-pong style).

Reload tmux config:

```bash
tmux source-file ~/.tmux.conf
```

## Keys that work from any pane

`lma`'s own keys work only while the inbox has focus. A tmux key works in any pane of any session: press the tmux prefix (`Ctrl-b` unless you changed it), then the key. Lemonaid binds none of these for you. Each is a few lines in `~/.tmux.conf`, which you add once and reload with `tmux source-file ~/.tmux.conf`. The keys below are suggestions; any free key works.

| Suggested key | What it does | The lines |
|---|---|---|
| `prefix Space` | Summons the [grove window](grove.md#the-grove-window-macos) over your terminal on macOS, starting it if needed; elsewhere it opens the terminal grove | printed by `lemonaid grove window binding` |
| `prefix G` | Opens the terminal [grove](grove.md) in a popup | printed by `lemonaid tmux popup grove --binding G --title ' lemon grove '` |
| `prefix l` | Shows or hides the inbox in a [scratch pane](#scratch-pane) | [Scratch pane setup](#setup-1) |
| `prefix L` | Moves the scratch pane between the left and the top | [Moving between top and left](#moving-between-top-and-left) |
| `prefix b` | Shows the brief of the lemon in this window, in a popup | [Brief view](#brief-view) |
| `prefix p` | Goes back to where you were before the last jump | [the back-navigation key](#add-a-back-navigation-keybinding-optional-but-recommended) |

`prefix Space` replaces tmux's own `next-layout`. A lemon can walk you through adding these: ask it to set up lemonaid's tmux keys, and it follows [for-lemons.md](for-lemons.md#setting-up-a-persons-tmux-keys).

## How it works

A lemon whose brief is hidden (`hidden: true` in its frontmatter, or an older brief's `Hidden: yes` line; add it with `lemonaid brief hide`) stays out of the default inbox while its brief has no special status. Reviewers without the line stay visible. Switching to their terminal, selecting or pinning their row, or changing their brief to `alert`, `blocked`, `running`, `merge`, `approve`, `review`, or `done` keeps them visible, as does a permission prompt or question waiting on you. A reviewer stays in history and the snoozed list under the usual rules.

When the scratch inbox has keyboard focus, its window's last selected lemon
pane still counts as in view. Moving the inbox cursor to another row does not
hide that lemon or remove its bar. Switching to another window changes
which lemon is in view.

### Switching to notifications

When you press Enter on a notification in the `lma` TUI:

1. Lemonaid looks up the TTY from the notification metadata
2. Queries tmux for that TTY and validates the saved session and pane identity when available
3. Saves your current location to `~/.local/state/lemonaid/tmux-back.json`
4. Runs `tmux switch-client -t <pane_id>` to switch to the target

If the saved location is gone, Lemonaid tries to resume the conversation in a
safe existing session. A TTY reused by another session is not a valid jump target.
Successful resumes update the row immediately, so selecting it again switches
to the resumed pane.
If tmux cannot answer or the recorded server differs from the current one, no
jump or resume is attempted.

### Back navigation

When you press `prefix + p`:

1. tmux calls `lemonaid tmux swap <session> <pane_id>` with your current location
2. Lemonaid reads the saved target, then saves your current location
3. Lemonaid outputs the target as `session|pane_id`
4. tmux switches to the target pane

Because the swap is atomic, pressing `prefix + p` repeatedly toggles between two locations.

The scratch inbox moves with you or hides, so a return to it would go nowhere
useful. When you switch or press `prefix + p` from the inbox, Lemonaid saves the
pane you used before you focused the inbox.

## CLI commands

- `lemonaid tmux back` - Switch to the saved back location
- `lemonaid tmux swap <session> <pane_id>` - Swap back location and print target (for keybinding integration)
- `lemonaid tmux scratch` - Toggle the scratch lma pane (see below)
- `lemonaid tmux new [-s name]` - Create a new tmux session from a template
- `lemonaid brief show [<session>[:<window>]] --popup` - Show a session's brief in the sidebar when available, otherwise a popup (see below)

## Brief view

`b` in the inbox shows the selected session's brief. To see the brief for the
session you're in, without the inbox focused, bind a key to it:

```tmux
bind-key b run-shell -b 'lemonaid brief show "#{session_name}:#{window_index}" --popup'
```

Passing the window shows the brief of the lemon in it when a session holds several (an author
and its reviewer); from any other window, every lemon's brief is shown. With `--popup`, a
binding that passes only `#{session_name}` now also picks the window the key was pressed in,
as the binding above does.

With the scratch pane following on the left, the brief replaces the inbox inside that pane.
`b` in the inbox keeps focus there, so `Escape` or `q` restores the inbox. Up/down
arrows (or the configured alternatives) move between briefs; each is drawn at once, and
the main pane switches to its lemon just after, with the inbox pane keeping focus. The binding
above shows the current lemon's brief and focuses the inbox pane. Press `prefix+b` again to
restore the inbox. Switching to another window or session keeps the brief open, showing the
lemon there ([keybindings.md](keybindings.md#brief)). `prefix+l`
focuses the pane and keeps the brief. Use the mouse wheel to scroll a visible brief. The inbox
title and bottom edge turn teal (`[tui] focus_color`) when its tmux pane is selected
to receive keys; this reflects tmux focus, not whether the terminal app is frontmost.
With `[tui] unfocused_dim` set (see [config.md](config.md)) the whole inbox also fades while its pane is not selected.

When the scratch pane is on top, parked, or not following, the brief opens as a popup over
the client that pressed the key. Pressing the same key again closes it.
Each lemon starts with its inbox card, opened up, then its populated Executive Summary of
Results (expanded for the statuses in `summary_open`, otherwise one collapsed line) before what it needs from you; the brief's path
comes last. A brief without an attached session says so at the top.
From a window with no lemon, a session holding several shows its name as a bar across the top,
then one section per lemon (see [keybindings.md](keybindings.md#brief)).
The popup takes every key while it's open, so tmux can't see that press itself; the brief view
inside is told which prefix + key sequences run `brief show` and closes on them. It takes the
same question keys as the sidebar (see [keybindings.md](keybindings.md#questions)).

## Scratch Pane

The scratch pane provides an always-available lma inbox that can be toggled with a keybinding. Unlike running `lma` in a popup, the scratch pane stays running in the background, so there's no startup delay when showing it.

### Setup

Add to your `~/.tmux.conf`:

```tmux
# Toggle scratch lma pane
bind-key l run-shell 'lemonaid tmux scratch'
```

### Usage

1. Press `prefix + l` to show the lma inbox as a sidebar on the left of your current window
2. Select a notification with Enter — you'll switch to that session and the lma pane auto-hides
3. Press `prefix + l` again to bring it back

The keybinding is "idempotent" in that pressing it always gets you to the scratch pane:

- If the pane is hidden → show it
- If the pane is visible but not focused → focus it
- If the pane is visible and focused → hide it

### How it works

1. First toggle creates a tmux session (`_lma_scratch`) running `lma --scratch`
2. The pane is joined into your current window as a left split (or a top one; see [Moving between top and left](#moving-between-top-and-left))
3. When you select a notification, lma auto-dismisses by breaking the pane to its own window
4. Subsequent toggles show/select/hide the same pane (no restart, instant response)

State is tracked per tmux server in `~/.local/state/lemonaid/`, so multiple tmux servers won't conflict.

### Restarting it

```bash
lemonaid tmux scratch --restart
```

Replaces the `lma` process in place - the pane keeps its id, window, size, and
the recent placeholder follow mode has kept. A pane that was showing a brief comes
back showing it; one that was showing the inbox comes back on `scratch_view`. Killing
the pane instead discards that arrangement, which is what `prefix+: kill-pane`
followed by `prefix+l` used to do. In follow mode it also reinstalls the follow hooks,
so a new version's hooks take effect with its TUI.

### Showing the pane with the grove

If lemonaid restarts and the pane goes away, bringing it back and summoning the grove take two keys. To have the grove key do both, set:

```toml
[tmux-session]
grove_brings_follow_pane = true
```

Summoning the grove, as the window on macOS or the popup elsewhere, then shows the scratch pane in the window you pressed the key in, if it isn't showing there. It opens on `scratch_view`, and a pane already showing is left alone, so the key never hides it. The setting is off by default. A popup key made with `lemonaid tmux popup grove --binding KEY` follows it too once you print the binding again, since the new binding starts `lemonaid tmux grove-follow` in the background, which reads the setting.

### Follow mode

Follow mode keeps the scratch pane visible across window and session switches — it follows you everywhere, giving a persistent bird's-eye view of your lemon sessions.

It needs tmux 3.6 or later; see [tmux version](#tmux-version).

#### Enabling follow

```bash
lemonaid tmux scratch --follow
```

This enables follow for the current tmux server and installs switch and attach
hooks (`session-window-changed`, `client-session-changed`, and `client-attached`),
along with cleanup and resize hooks. Nothing goes in
`.tmux.conf`: the pane does not outlive the server, and showing it again on a new
server installs the hooks again.

The hooks run inside the tmux server - `if-shell -F` to decide, `run-shell -C` to
join - with no shell process. A switch fires both hooks, and hooks run one after
another in the server, so the second finds the pane already joined and does
nothing. The pane is in place before tmux redraws the window you switched to.

Only a session some client is showing pulls the pane in. A window created or
selected in a session nobody is attached to - a script opening a session, a lemon
adding a window to its own - leaves the pane where you can see it.

The pane is swapped, not moved. The last window it left keeps a placeholder pane
in its slot - a bare `sleep`, visible as an empty pane - so switching straight
back does not resize that window's own panes. Older placeholders are removed:
there is at most one outside the parking session, rather than one in every window
ever visited. Revisiting an older window creates a new slot and changes its layout
once again. This keeps the common back-and-forth switch stable without accumulating
panes indefinitely.

When a window's real panes have all exited, the placeholder left behind is killed.
The window then has nothing in it, so tmux closes it, and a session with no windows
follows - which means exiting your last shell ends the session as it would without
follow mode. Where an attached client goes next is `detach-on-destroy`, which is
yours to set: `off` switches it to another session rather than detaching it.

Flipping position or turning follow off removes every placeholder; the
saved size is re-asserted whenever a window is resized, so a font change costs the
window's own panes columns rather than the sidebar.

The hooks read tmux global options (`@lemonaid_follow`,
`@lemonaid_scratch_pane`, `@lemonaid_scratch_position`, `@lemonaid_scratch_width`,
`@lemonaid_scratch_height`), mirrored from the state files whenever they change.
They also track the last placeholder in `@lemonaid_recent_placeholder` on this server.

Older versions had you add three `set-hook ... run-shell -b ".../tmux-scratch-follow.sh"`
lines to `.tmux.conf`. Remove them; `--follow` says so if it sees them.

#### Behavior in follow mode

- **Switching sessions/windows**: The scratch pane follows automatically, preserving its size
- **Layout**: a left pane always renders sessions as cards and a top pane always as columns, whatever size tmux hands it at any instant
- **`prefix + l`**: Toggles focus between the scratch pane and your main pane (never hides)
- **`q` in lma**: Temporarily parks the pane. The next `prefix + l` brings it back with follow still active
- **Selecting a notification**: Switches to that session; the scratch pane follows via the hook
- **Focus**: The scratch pane never arrives focused, and never leaves the placeholder focused behind it. A switch made from inside the inbox puts focus back on the pane you came from
- **Resizing**: Save a manual resize with `Ctrl`+`s`, or enable autosave below, to preserve it across switches

#### Disabling follow

```bash
lemonaid tmux scratch --unfollow
```

This disables follow for the current tmux server. The hooks stay installed but do nothing until `--follow` turns it back on.

#### Config bootstrap

To have follow enabled by default for new tmux servers:

```toml
[tmux-session]
follow_scratch = true
```

When the scratch pane is first toggled on a new server, the follow state file is bootstrapped from this config value. After that, `--follow` / `--unfollow` controls the per-server state independently.

### Options

The default scratch pane height (in rows) is configurable:

```toml
[tmux-session]
scratch_height = "12"
```

#### Saving the pane size

In follow mode, resizing the pane shows a `save pane width now` or `save pane
height now` hint. Press `Ctrl`+`s` to persist that dimension. Width and height
are saved separately and survive a tmux server restart.

To save resizes automatically:

```toml
[tmux-session]
autosave_scratch_size = true
```

Restart the scratch inbox after changing this setting (`lemonaid tmux scratch
--restart`). Autosave accepts a changed split dimension after it has settled for
about a second. Border drags and keyboard resizes work with existing bindings,
including resizing the adjacent work pane. `Ctrl`+`s` remains the explicit save
and fallback for a change autosave skipped.

Autosave ignores startup geometry, parked panes, zoom, explicit `select-layout`, and
changes during follow, position or client-size transitions. A saved width of 58
fitted to 40 columns in a narrow terminal stays 58. It observes only the visible,
managed scratch pane while follow is on, using one server-wide preference even
with several clients. Other inboxes and popups cannot autosave the scratch size.

A stable size change from an external `resize-pane` command is treated like a
manual resize. Layout cycling with `next-layout` or `previous-layout` also counts
as a size change: tmux does not expose separate hooks for those commands. Use
`select-layout -n` or `select-layout -p` to cycle layouts without autosaving their
geometry. Autosave detects geometry drift, rather than the input device or person
that caused it. Resizes made during a transition may need `Ctrl`+`s`.

#### Moving between top and left

`scratch_position` in `[tmux-session]` sets which edge the pane starts against, but you can move it without touching config:

```bash
lemonaid tmux scratch --flip          # to the other edge
lemonaid tmux scratch --position left # to a specific one
```

Bind it for use from anywhere:

```tmux
bind-key L run-shell 'lemonaid tmux scratch --flip'
```

`F` does the same from inside `lma`. The pane moves in whatever window it currently occupies, so the binding works from any window rather than only the one you can see it in.

Each edge keeps its own size - `scratch_height` in rows for the top, `scratch_width` in columns for the left - so flipping back and forth doesn't lose the size you chose for either.

The `--height` CLI flag overrides the config for a single invocation:

```bash
lemonaid tmux scratch --height 15
```

## Session shapes and presets

A shape lists the windows of a new session, and a preset chooses the lemon that runs in one of them. Define both in `~/.config/lemonaid/config.toml`:

```toml
[tmux-session.shapes.work]
windows = ["emacsclient -nw .", "", ""]
lemon_window = 1

[launch]
default = "claude"
shape = "work"

[launch.presets.claude]
harness = "claude"
args = ["--remote-control"]
```

Each entry in `windows` creates a window, and an empty string is a shell. `lemon_window` is the 0-based window that gets the lemon. Start one with `lemonaid place open feat/thing --preset claude --shape work`, or in an existing session with `lemonaid lemon start SESSION:WINDOW --preset claude` (`:WINDOW` for your own session). See [the configuration reference](config.md#independent-session-shapes-and-lemon-presets).

### Legacy templates and `tmux new`

`lemonaid tmux new` creates a session from a `[tmux-session.templates]` entry and takes your terminal to it, unless you pass `-d` or a lemon runs it without `--switch`; it does not read shapes or presets yet. The same entries still work as `place open --harness NAME`, the old form of `--preset`.

```toml
[tmux-session.templates]
claude = [
    "emacsclient -nw .",
    "claude",
    "",
]
default = "claude"
```

Each entry in the list creates a window, and an empty string is a shell. `default`, used when no template is named, can be a list of its own or the name of another template.

```bash
# Create session with auto-derived name from directory path
# e.g. ~/play/lemonaid -> "play-lemonaid", ~/work/project -> "work-project"
lemonaid tmux new

# Create session with explicit name (like tmux's -s flag)
lemonaid tmux new -s my-feature

# Use a different template
lemonaid tmux new --from no-emacs

# Create in a specific directory
lemonaid tmux new --dir ~/work/project

# Create detached (don't switch to it)
lemonaid tmux new -d
```

### Claude session naming

Lemonaid automatically derives notification names from the tmux session name, so Claude sessions created with `lemonaid tmux new` will show the session name in the inbox without any extra configuration.

If you want to also set Claude's internal session name (via `/rename`), you can use:

```bash
lemonaid tmux new --rename
```

Note: Due to tmux timing issues, the submit key may not be delivered automatically - you may need to submit the rename yourself. If Enter inserts a newline in Claude, set `backends.claude.submit_key` as described in [the config reference](config.md#backendsname).

## Window Colors

Lemonaid colors each tmux tab by its directory or program, with deterministic colors based on directory names. Each directory gets a consistent color, making it easy to visually identify windows at a glance.

The scout host keeps every window's label in two window options: `@lemonaid_label`, and `@lemonaid_label_current` for the current window. A third, `@lemonaid_lemon`, marks a window whose label is a [lemon label](#lemon-labels). It runs one tmux control-mode client per server, attached to its own `_lma_labels` session, and relabels a window only when its active pane's path, command, title or pid changes. With a [lemon label](#lemon-labels), it also relabels a window whose lemon or template differs the next time it lists the windows. The status line reads the options, so drawing it starts no process. `lemonaid tmux labels` registers the server and starts the host if none runs. Run it from your tmux config so the labels return whenever tmux starts. A window with no label yet shows its command. The same client also keeps a listing of the server's clients and panes, which the inbox reads to tell which panes you are looking at instead of running `tmux` each second.

### tmux.conf setup

```tmux
# Enable true color support
set-option -g default-terminal "tmux-256color"
set-option -sa terminal-features ',xterm-256color:RGB'

# Window status with colored directory names, kept by the scout host
run-shell -b 'lemonaid tmux labels'
set -g status-interval 5
setw -g window-status-format " #I:#{?@lemonaid_label,#{@lemonaid_label},#{pane_current_command}} "
setw -g window-status-current-format " #I:#{?@lemonaid_label_current,#{@lemonaid_label_current},#{pane_current_command}} "
setw -g window-status-style none
setw -g window-status-current-style "bg=colour238,bold"
setw -g window-status-separator "│"

# Session name with a colored background
set -g status-left '#[bg=#5865F2,fg=#FFFFFF,bold] #{session_name} #[default]'
```

`lemonaid-tmux-window-status` and `lemonaid-tmux-session-name` still format one tab or session name when run through `#()`, as older configs do. Each call starts Python, about 47 ms of CPU, for every visible tab at every status interval.

### Lemon labels

A tab running Claude or Codex reads `claude` or `codex`, so several lemons in one repo look the same. To label each such tab with its lemon instead, give a template:

```toml
[tmux-window]
lemon_label = "🍋 {name} ({model_short})"
```

which shows `🍋 SkullHen (Opus 5.5)`. The template can use these fields:

| Field | Example | What it is |
|---|---|---|
| `{name}` | `SkullHen` | The name half of the lemon's Lemon-ID (`SkullHen.billing-retries`, see [briefs](briefs.md)) |
| `{slug}` | `billing-retries` | The other half |
| `{model}` | `claude-opus-5-5` | The model its inbox row records |
| `{model_short}` | `Opus 5.5` | The short model name the inbox shows; empty for a model lemonaid doesn't recognize |
| `{emoji}` | `🦊` | The emoji set for it with `lemonaid inbox emoji`; empty when none is |
| `{harness}` | `claude` | `claude` or `codex` |

The template is a Python format string. A field can take a format spec, such as `{slug:.15}` to cut the slug to 15 characters; how wide the tab gets is up to you. `{{` and `}}` write literal braces. An empty field leaves the text around it in place, so `"{emoji} {name}"` starts with a space for a lemon with no emoji. tmux formats (`#{...}`) can't be used, though styles such as `#[bold]` can. A template with any other field, a control character such as a line break, or one that doesn't parse, is ignored. Any `lemonaid` command that reads the config, such as `lemonaid config show`, then prints a `Warning:` line on stderr saying why.

The label client finds the lemon by the pane its hook recorded, so the label does not depend on the pane's title. A tab uses the template only when its active pane runs Claude or Codex and that session has a brief whose ID has a name. A lemon with no brief, or an older brief ID with no name, keeps its usual label, and so does a template that comes out blank, such as `{emoji}` for a lemon with no emoji. The label's color comes from a hash of the lemon's name, as a directory's does, so two lemons can share one. The model is empty until a new lemon's first reply.

The label client checks the lemons only when it lists the windows. A label gains its lemon after the brief is attached, at the next switch of window, session or a window's active pane, or change to the title, path or command of a window's active pane; until then the tab keeps its usual label. It loses its lemon the same way after the brief is detached, and within about a second when the harness exits. A newly set template shows at the next change to the title, path or command of a window's active pane, because with no template set, switching windows or sessions lists nothing. Restarting the scout host applies any change at once.

The scout host sets the window option `@lemonaid_lemon` to the lemon's name on each window whose label is its lemon label, and unsets it on every other window. It unsets an old name just before it changes the window's label and sets a new one just after, so a tab drawn between the two shows your format's own fallback, never a label under the wrong lemon's name. So a status line that draws its own tabs through `#()` can still show lemonaid's label on a lemon's tab only:

```tmux
setw -g window-status-format " #I:#{?@lemonaid_lemon,#{@lemonaid_label},#(my-window-status #{pane_current_path})} "
setw -g window-status-current-format " #I:#{?@lemonaid_lemon,#{@lemonaid_label_current},#(my-window-status --current #{pane_current_path})} "
```

The option holds the name, not just a flag, so a format can also show the lemon's name somewhere else, such as `#{@lemonaid_lemon}` in `pane-border-format`. With no template set, no window has it.

opencode lemons keep their `opencode` label, because their hook records no tmux pane. The `lemonaid-tmux-window-status` command run through `#()` never shows lemon labels.

### Shell integration

tmux keeps two directories for each pane:

- `#{pane_current_path}` is the working directory of the foreground program in the pane. tmux gets it from the operating system. It needs no shell setup.
- `#{pane_path}` is the directory from the last OSC 7 escape sequence that the pane printed. It is empty until a program in the pane prints OSC 7.

The tab label uses `#{pane_path}` when it has a value. Otherwise it uses `#{pane_current_path}`. So window colors work without shell setup. tmux tells the label client about changes once a second, so a `cd` shows in the label within about a second, with or without OSC 7. An older `#()` config shows a `cd` at the next status redraw instead. Without OSC 7, that redraw can come up to `status-interval` (15 seconds by default) later. tmux redraws the status line when it reads an OSC 7.

The two directories can be different. For example, over `ssh`, `#{pane_current_path}` is the local directory of the `ssh` process. `#{pane_path}` is the remote directory if the remote shell prints OSC 7.

To set `#{pane_path}`, make your shell print a plain OSC 7 before each prompt:

- **Use a plain sequence.** Do not wrap OSC 7 in `\ePtmux;...\e\\`. tmux sends a wrapped sequence to the outer terminal, or discards it when `allow-passthrough` is off. tmux does not read it.
- **Print it before each prompt, not only after `cd`.** A program in the pane, such as `ssh`, can print its own OSC 7. `#{pane_path}` keeps that value until your shell prints OSC 7 again. If your shell never prints OSC 7, the label keeps that program's directory after the program exits, even after a `cd`.
- **Escape each `%` in the path as `%25`.** OSC 7 sends a URL, so the label decodes `%XX` escapes in it. Without the escape, a directory named `%41` shows as `A`. The snippets below escape only `%`. The label shows other characters, such as spaces, as they are.

Some shells and frameworks already print OSC 7. oh-my-zsh prints it before each prompt, but not over SSH or when `INSIDE_EMACS` is set (see its `lib/termsupport.zsh`). Since 0.23, xonsh prints it at startup and after each directory change, but not before each prompt. You can add a snippet below with them. A second OSC 7 does no harm.

#### Bash

```bash
# Add to ~/.bashrc
if [ -n "$TMUX" ]; then
    __tmux_osc7() {
        printf '\e]7;file://%s%s\e\\' "$HOSTNAME" "${PWD//\%/%25}"
    }
    PROMPT_COMMAND="__tmux_osc7${PROMPT_COMMAND:+;$PROMPT_COMMAND}"
fi
```

#### Zsh

```zsh
# Add to ~/.zshrc
if [[ -n "$TMUX" ]]; then
    autoload -Uz add-zsh-hook
    __tmux_osc7() {
        printf '\e]7;file://%s%s\e\\' "$HOST" "${PWD//\%/%25}"
    }
    add-zsh-hook precmd __tmux_osc7
fi
```

#### Fish

```fish
# Add to ~/.config/fish/config.fish
if set -q TMUX
    function __tmux_osc7 --on-event fish_prompt
        printf '\e]7;file://%s%s\e\\\\' (hostname) (string replace -a '%' '%25' -- $PWD)
    end
end
```

In fish, `\\` in single quotes is one backslash. So `\e\\\\` gives printf `\e\\`, and printf prints ESC and `\`.

#### Xonsh

```python
# Add to ~/.xonshrc
import os
import platform
if "TMUX" in ${...}:
    @events.on_pre_prompt
    def _report_cwd_to_tmux(**kw):
        print(f"\x1b]7;file://{platform.node()}{os.getcwd().replace('%', '%25')}\x1b\\", end="", flush=True)
```

### App title integration

When running Python/Node apps, tmux shows the interpreter name (e.g., "python3.12") instead of the app name. To fix this, apps can set the terminal title:

```python
# Set terminal title on startup
import sys
sys.stdout.write("\033]0;myapp\007")
sys.stdout.flush()
```

The label prefers `#{pane_title}` over `#{pane_current_command}` when the process is an interpreter (python, node, etc.) and the title looks meaningful.

For apps that do not set a useful title, configure their console-script name.
Lemonaid will find it in the interpreter command line and show it by itself:

```toml
[tmux-window]
named_processes = ["queue-console"]
```

### Customization

The color constants remain source-level customization in
`src/lemonaid/window_status.py`:

- `palette.SLOTS` (`src/lemonaid/palette.py`) - The generated colors names hash into: hues 10 degrees apart in three lightness tiers, with near-identical ones dropped. See [Name colors](#name-colors).
- `DIR_COLORS` - Override colors for specific directory names
- `PROCESS_COLORS` - Override colors for specific process names
- `HIDDEN_PROCESSES` - Shells/wrappers that shouldn't appear (just show directory)
- `INTERPRETER_PROCESSES` - Interpreters where pane_title is preferred

### Name colors

Directory and process names, `lma` project labels and group headers all take their color from `lemonaid.palette`. A name hashes to one of 41 slots covering the whole hue wheel, no two of them near-identical (OKLab distance of at least 0.05).

- Every slot has the same saturation, so none is grey.
- Every slot has a luminance giving 7:1 to 12:1 contrast against black, so it reads under the black text of a group header and against a dark terminal background.
- No hue is excluded for resembling a status color, so a name sometimes shares a hue with one.

Colors are 24-bit hex. tmux and the inbox quantize them to the nearest 256-color entry on terminals without truecolor, which keeps hue and contrast. On a light background name text has less contrast; header fills are unaffected.

`python scripts/palette_swatches.py` prints the slots beside the status colors, and checks that no two groups' colors are close (`--db PATH` checks a real inbox database, read-only).

Groups hash too, then move off any look-alike among the current groups, and `lemonaid group color` can set one; see [Group colors](config.md#group-colors). `DIR_COLORS` doesn't apply to groups.

## Surviving a crash

An uncaught inbox or brief-popup error saves its full traceback, lemonaid version,
and Python version to `~/.local/state/lemonaid/logs/errors.log` before the TUI exits.
CLI errors use the same file. `LEMONAID_STATE_DIR` overrides the state directory,
including for sandbox runs.

When tmux dies the sessions go with it. The inbox does not - it holds every
active lemon, its working directory, and (once recorded) which tmux session and
window it was running in.

```bash
lemonaid tmux doctor                 # what could be restored, and what could not
lemonaid restore --dry-run           # the layout that would be rebuilt
lemonaid restore                     # rebuild it, and wait for the lemons to start working
lemonaid attach                      # ask, rebuild it, and open tmux on the lemon heard from last
```

With nothing lost, `lemonaid attach` opens the session you were last in and starts nothing. `--yes` skips the question. Run inside tmux, it switches the client once it has restored. It reads only the tmux server on the default socket, or the one you run it in.

`lemonaid tmux restore` and `lemonaid restore tmux` are the same command. Restore asks each lemon's front end to bring it back, and only tmux can yet; a lemon lost in another terminal is reported not restored. For a mass kill that leaves tmux running, see [recovery](recovery.md).

Restore brings back only lemons that were **lost**: their recorded tmux socket has no
server, or the server on it started after the one their session was made on. It judges
that itself, so it works with no inbox running, and the inbox's watcher judges the same
way: it marks a lost lemon's row and leaves it in the inbox rather than archiving it.
It checks every 30 seconds, and checks a lemon's server again before archiving it.
A lemon whose pane was closed on a server that still runs, one that was quit (its
harness's `SessionEnd`, including `/clear`), and one whose place was tossed are archived,
and restore leaves them alone. A row records why it ended under `ended` in its metadata
(`server-lost`, `crashed`, `pane-closed`, `process-exited`, `user-exit`, `replaced`,
`tossed`, `archived` or `dismissed`), and loses it when the lemon is heard from again.

Restore brings back only lemons recorded on the tmux server it opens windows on: the one
it runs under, or tmux's default socket. A lemon lost with a server on another socket is
reported `not restored`, naming that socket; `lemonaid restore dismiss` archives it.

### Telling a quit from a crash

A harness that stops while its pane and server still run was either quit or killed.
Each harness says which through its `SessionEnd` hook, which `lemonaid hooks install`
adds for both Claude and Codex:

| How it ended | Claude reports | Codex reports |
|---|---|---|
| Ctrl-D, `/exit`, `/quit`, Ctrl-C twice, logging out | its own reason (`prompt_input_exit`, `logout`) | `other` |
| `/clear` | `clear` | |
| a signal (`kill`, an OOM kill, a shutdown) | `other`, or nothing for SIGKILL | nothing |

A quit is archived as `user-exit`. A stop with no quit reported is marked `crashed`: its
card stays, and `lemonaid restore` resumes it in its own pane when that pane sits idle
at a shell, else in its window or the next free one. `lemonaid restore dismiss` archives
it instead. The inbox doesn't restore a crash by itself, since only a lost server
triggers `--auto`.

A pane counts as idle when its shell is interactive and holds the terminal's foreground,
so a command, a script or an `exec` started there keeps restore out of it. A loop of shell
builtins typed at that prompt (`while :; do :; done`) looks the same as an idle shell, and
restore would replace it.

That needs the harness's reports to reach lemonaid: Claude's hook installed with
`disableAllHooks` set in none of its settings, and Codex's hook enabled and trusted in its
`/hooks` as installed, with its shared app-server daemon off (a session in the daemon
reports nothing when quit). Otherwise a stop is archived as `process-exited`, as
before. Closing a lemon's pane is a quit for both.

### Restoring by itself

`lemonaid restore --auto` is the same command run by a trigger: it reads
`[restore] auto` (see [config](config.md#restore)), and with `ask`, the default, leaves one
inbox row to restore or dismiss the lost lemons from; with `on` it restores them. A lock
makes two triggers, or a trigger and a person, one run. Two things trigger it:

- the inbox, when it starts, when it finds lemons newly lost, and when tmux runs again
  after it found none running (it checks every 30 seconds);
- tmux itself at server start, with this line in `~/.tmux.conf`:

  ```tmux
  run-shell -b 'lemonaid restore --auto'
  ```

A restore started this way, or from the inbox row, never starts tmux: it puts lemons back
only into a server that runs, and the rest stay lost, listed in the row, until you start
tmux. `lemonaid restore --into-running` does the same by hand; a plain `lemonaid restore`
starts the server it needs.

A deliberate `tmux kill-server` looks the same as a crash, so with `auto = "on"` it
restores too; `lemonaid restore dismiss --all` says you meant it.

### Knowing beforehand

Every minute the inbox checks which running lemons a restore would miss: no recorded
window or tmux server, no way to resume, or a transcript that is gone, and running lemon
panes with no inbox row. It lists them in one row, `lemonaid:restore-readiness`, which goes
away once nothing is missing. Only lemons in a terminal lemonaid can restore (tmux, so far) are
checked. Nothing adopts an unknown pane by itself, since matching it to
its conversation is a guess; `lemonaid tmux adopt` does it with you watching.

```bash
lemonaid restore dismiss claude:1a2b    # don't bring this lost lemon back; archive it
lemonaid restore dismiss --all          # after killing tmux on purpose
```

A row with no recorded socket, or one on a server that is running but whose session order
was never recorded, can't be judged, so restore leaves it out and the watcher archives it
as before when its pane is gone.

Restore finishes by pointing every active lemon's row at the pane its own
process runs in, including lemons in sessions it skipped. If the inbox can't
jump to a running lemon, running `lemonaid restore` again repairs its row
without starting anything; `--dry-run` lists what it would change.

### Bringing lemons back to work

Restore works one lemon at a time and can be run any number of times; it does only
what is still undone. A lost lemon already running somewhere, resumed by hand, has its
row pointed at its pane and is left alone. Each other one goes back to its recorded
window. When that index is taken, by a window that runs now or by another lemon
recorded in the same window, it gets the next free index and its row records where it
went. A missing session is recreated; a running one gains the windows it lacks and
nothing in it is touched.

A session restore recreates also gets the default layout's other windows (the
`[launch] shape`, or the legacy `default` template; see
[config](config.md#independent-session-shapes-and-lemon-presets)), as `place open` makes
them. They open after every lemon window, so each lemon keeps its recorded index. Each
layout window goes at its layout position, unless a lemon is there, and then at the
session's lowest free index. `lemon resume --recreate` and `tell --wake` recreate a
missing session the same way, and resume the lemon in the layout's lemon window. A plain
`tell` recreates no session: its message waits until `tell --wake` brings the lemon back.

Each lemon is resumed with the model and effort it was started with: lemonaid records a
harness's own arguments when its session starts, and puts `--model` and `--effort`
(Codex: `-m` and the `model_reasoning_effort` override) back on the resume line unless
`resume_command` sets them. A lemon whose transcript is gone is not started, since a
resume would open an empty conversation under its name.

Restore first makes every window it will start a lemon in, in the order tmux first made
their sessions and then by index, so sessions and windows come back in the order they had.
Until its lemon starts, a window says which lemon is coming and runs no shell, so nothing
typed there runs.

Then lemons start `[restore] parallel` at a time (4 by default; see
[config](config.md#restore)), the one heard from most recently first, and the next one
starts as soon as one is running. Selecting a lemon still lost, in the inbox, the grove or
with `lemonaid go`, has the restore start it next; nothing else resumes a lost lemon while
a restore runs. The inbox row that says a restore is under way counts the lemons back.

A lemon counts as restored only when its own Claude or Codex
process runs in the window it was given. One that doesn't within
`verify_seconds` is stopped and started once more; if it fails again its window is
closed, its row stays lost with the reason, and it is listed in the inbox's one
`lemonaid:restore` row.

A resumed lemon comes back with none of its background tasks, and gets back what it needs
as soon as it runs, while the rest still start. One whose push scout
runs, and whose session takes what the scout pushes, gets its subscriptions back with
no prompt (`subscribed`). Only a lemon that can't be pushed to is prompted, typed into
its composer: to rearm the waiters its brief lists, and, when its brief's Status was
`running` or a `lemonaid run` of its was killed, that the processes it started are
gone. A pushable lemon gets that last note in its mailbox instead. A lemon with no
brief gets no prompt, and an OpenClaw or opencode lemon is reported `rearm by hand`.

Restore then waits (`--wait`, 180 seconds by default) for each prompted lemon
to be heard from in the inbox, printing progress as it goes, and reports every
lemon:

```
subscribed       alpha:1                  checkpoint growth
no brief         beta:2                   notes
stuck            beta:3                   tenant views  (Codex's folder-trust prompt)
working          alpha:2                  review fixes
not restored                              old notes  (its conversation's transcript is gone)
```

`stuck` means the harness is still running but silent, and `exited` that its
pane is back at a shell; either way the pane's last lines say why. It exits 1
if any lemon is stuck, exited, has to be rearmed by hand, lost its brief, or
couldn't be restored.

The prompts, the waiting and the report don't depend on the terminal. A
backend provides the rest: which sessions are already running, placing each
lemon's window, and showing what a lemon's pane looks like. Another backend can
reuse everything else. That could be a
different terminal, or a mode that leaves the layout to a tool like
tmux-resurrect and only resumes the lemons and gets them working. Neither
exists yet.

### Check before you need it

`doctor` is the one to run first, and to run occasionally when nothing is wrong:

```
Coverage
  13 agent panes running on this tmux server
  6 sessions in the inbox
  9 running panes the inbox does not know about

Restore
  5 of 6 inbox sessions could be resumed
  4 of those have a recorded tmux window to be placed in

SessionStart hook
  installed
```

Every way restore fails is otherwise silent. A session whose transcript is no
longer on disk looks restorable right until `claude --resume` starts a fresh
conversation instead - which reports no error, so the failure looks like
success. `doctor` names those before a crash rather than after.

### Adopting what is already running

```bash
lemonaid tmux adopt --dry-run       # what would be adopted
lemonaid tmux adopt --skip-guesses  # only the unambiguous matches
lemonaid tmux adopt                 # all of them
```

`doctor` reporting running panes the inbox does not know about is the common
case after installing the hook, since it only records sessions started or
resumed after it. Those panes are still running, which means the facts can be
recovered: `adopt` matches each to its conversation by working directory and
most recent activity, and records the window it is in.

Where the match is a guess it says so — several panes in one directory, two
directories resolving to one conversation, or a conversation already running
elsewhere in the inbox. Adopting a guess points a session at the wrong
conversation, so `--skip-guesses` takes only the certain ones.

### The SessionStart hook

```bash
lemonaid hooks install --harness claude            # with lemonaid's other Claude hooks
lemonaid hooks install --harness claude --dry-run  # say what would change
lemonaid claude hooks                              # this hook alone; --uninstall removes it
```

Without it, a session is recorded only when it speaks - so a session you have
not talked to yet is invisible, and those are exactly the ones whose position
you will not remember.

Sessions register as working, never as unread. One that has not spoken is not
asking for anything.

The hook fires on resume as well as startup, which is what makes a restored
session findable again: its identity (`session_id`, `cwd`) survives the crash,
but the pane it runs in does not, so the new location is reported rather than
guessed from a tty.

### What restore does and does not bring back

Windows keep their recorded index, so a window lemonaid knows nothing about -
an editor, a shell - comes back as an empty gap rather than shifting the others
down. Sessions are restored detached, and one already running is left alone.

Not restored: pane splits (one window comes back as one pane), and two lemons
sharing a window collapse to one. Restore knows a gap existed, not that emacs
lived in it.

## Advantages over WezTerm integration

- **Simpler**: Direct CLI commands, no escape sequences or Lua callbacks
- **More reliable**: tmux's architecture is simpler and more predictable
- **Portable**: Works with any terminal emulator
- **Debuggable**: Easy to test commands manually

## Troubleshooting

### Switching doesn't work

1. Make sure you're running inside tmux (`echo $TMUX` should show something)
2. Check the saved location: `lemonaid inbox list --json | jq`. A recorded pane
   identity still resolves when a later hook omits the TTY; a TTY alone cannot
   override a mismatched recorded identity.
3. Test manually: `tmux switch-client -t %5` (replace %5 with actual pane ID)

The inbox repairs saved Codex locations in the background at startup and every
ten seconds when the Codex process running the Codex thread is in one live terminal.
Codex clicks use the recorded pane identity and tmux directly, without process
scans or location repair. Without a recorded pane or usable TTY, a Codex click
is refused; cwd alone cannot identify it. Other backends keep their existing
process-aware directory fallback. Until background repair corrects an old row,
clicks and the attention marker trust its saved pane and TTY. An author and reviewer sharing a directory are repaired by
their separate threads, preserving names, messages, read state and timestamps.
Notifications for a Codex thread that Codex doesn't know, including automatic recaps, are
ignored before they can create a row. Linked windows count as one physical pane.
Unavailable process information or ambiguous ownership leaves saved rows unchanged.

Jumps log the channel, resolved session and pane, and whether tmux accepted the
switch in `/tmp/lemonaid.log` (or `$LEMONAID_LOG`). The client listing immediately
after the command records which pane the attached clients actually show.
Location repairs, refusals and resume failures are logged there too.

### The sidebar stays behind when you switch windows

Check your tmux version with `tmux -V`. Follow mode needs 3.6 or later; on an
older tmux the hook runs but its condition is never true, so nothing joins the
pane into the new window. See [tmux version](#tmux-version).

### Back navigation goes to wrong location

Check the saved location:

```bash
cat ~/.local/state/lemonaid/tmux-back.json
```

Clear it if stale:

```bash
rm ~/.local/state/lemonaid/tmux-back.json
```

### PR hyperlinks

Inbox PR numbers with a URL support the terminal's modifier-click gesture (for example Ctrl-click or Cmd-click). Textual emits OSC 8 hyperlinks for the number in both inbox layouts. In tmux 3.4 or newer, enable hyperlinks for your outer terminal in your tmux config, using its `TERM` pattern:

```tmux
set -as terminal-features ',xterm*:hyperlinks'
```

Reload your tmux config and reattach the client. The terminal itself must support OSC 8 links; a hook without the optional URL field shows a plain number. [tmux's hyperlink feature](https://github.com/tmux/tmux/blob/master/tty-features.c) controls forwarding these links to the terminal.

## Fast popups

`lemonaid tmux popup NAME` shows an app in a popup that fills the current client, or leaves
`popup_margin` cells clear on each side (`[tmux-session]`, default 0). The grove is one.

Starting Python for every popup is slow, so the app runs all the time in a hidden session,
`_lma_NAME`, and the popup attaches to that session, showing what the app has already drawn.
The app closes the popup by detaching it and keeps running for the next one. The resident
carries the caller's `LEMONAID_*` settings, and is restarted when a later caller's settings or
the installed build differ.

For a key that never starts Python, add what `lemonaid tmux popup NAME --binding KEY` prints to
your tmux.conf. It is plain tmux commands: it closes the popup on any other client, records the
client in `@lemonaid_popup_client` on the resident's session and opens the popup, closes the popup when pressed inside it, and runs
`lemonaid tmux popup NAME` only when the resident isn't running.

An app is a module named `lemonaid.NAME.popup_app` with `run(opener, rename_session, hide)`,
which runs for as long as its session lives: `opener()` is the tmux client the popup was last
opened over, `rename_session(old, new)` renames a tmux session, and `hide()` closes the popup.
The app never imports lemonaid's tmux code.

