# Configuration Reference

Config file: `~/.config/lemonaid/config.toml`

Created automatically on first run, or with `lemonaid init`.

## `[backends.<name>]`

Per-backend configuration. `<name>` is the backend prefix (`claude`, `codex`, `openclaw`, `opencode`, or any custom backend).

| Key | Default | Description |
|-----|---------|-------------|
| `resume_command` | *(built-in per backend)* | Shell command template for resuming a session. Placeholders like `{session_id}` are filled from notification metadata, then the result is `shlex.split` into argv. |
| `submit_key` | `"Enter"` | Key lemonaid sends when submitting text to a running Claude or Codex composer. `"C-Enter"` sends literal CSI-u Ctrl+Enter bytes through tmux; use it when Enter inserts a newline in the harness. |

Built-in defaults (used when no `resume_command` is configured):

| Backend | Default |
|---------|---------|
| `claude` | `lemonaid claude resume {session_id}` |
| `codex` | `codex resume {session_id}` |
| `openclaw` | `openclaw --session {session_key}` |
| `opencode` | `opencode --session {session_id}` |

`lemonaid restore` starts a Claude or Codex lemon on a prompt by adding it as the last argument, so a
custom `resume_command` for either must take a prompt there, as `claude --resume` and `codex resume` do.

To add flags to Claude resumes:

```toml
[backends.claude]
resume_command = "lemonaid claude --allow-dangerously-skip-permissions --resume {session_id}"
```

`lemonaid claude` followed by a flag runs `claude` with the same arguments,
after changing to the project directory recorded for the `--resume` session.
When that directory is gone, it uses the nearest surviving parent and resumes
from the saved transcript path. Configured flags and any first prompt are kept.
Modern Claude versions can also resolve a session ID across projects directly.
Codex resumes from a surviving parent with `--cd` when its directory is gone;
an existing `--cd` or `-C` in its configured resume command takes precedence.
If that configured directory is gone too, its nearest surviving parent is used.

When both harnesses use Ctrl+Enter to submit, configure both backends:

```toml
[backends.claude]
submit_key = "C-Enter"

[backends.codex]
submit_key = "C-Enter"
```

This setting applies to lemonaid's interactive submissions, including Claude's optional
`tmux new --rename` and handoff recovery prompts. It does not change the Enter used to
start shell commands. Configure each harness's own keybindings to submit with Ctrl+Enter
before enabling it here; see [Claude's keybindings](https://code.claude.com/docs/en/keybindings)
and [Codex's TUI keymap](https://learn.chatgpt.com/docs/config-file/config-basic#tui-keymap).

## `[docs]`

Which docs a lemon loads when its session starts, and which it is given as it works.

| Key | Default | Description |
|-----|---------|-------------|
| `mode` | `"classic"` | The docs mode of a lemon started without `--docs`: `classic` or `packages`. |
| `classic` | `""` | A Markdown file whose `@` imports name the always-loaded docs; unset gives Codex none. |
| `roots` | `[]` | Folders, or single Markdown files, whose docs declare packages and triggers in their frontmatter; see [doc-delivery.md](doc-delivery.md). |
| `default-branch-check` | `""` | A shell command, run in a session's folder when it starts, that exits 0 when that folder is on its repo's default branch. A package for `branch: not-default` needs it. |

```toml
[docs]
mode = "classic"
classic = "~/notes/always-loaded.md"
roots = ["~/notes/lemons"]
default-branch-check = 'test "$(git branch --show-current)" = main'
```

In `classic` mode a lemon loads the docs `classic` names, the same in every session. Claude
Code loads them itself, when `~/.claude/CLAUDE.md` imports the `classic` file, so a lemon
keeps them through compaction. Codex has no `@` imports, so lemonaid's Codex SessionStart
hook expands the file the way Claude Code does and passes the text to Codex: on a new
thread, after `/clear` and after compaction, but not on a later resume or a fork, whose history
already holds it. See [codex.md](codex.md#always-loaded-docs) for the hook setting it needs.

In `packages` mode a lemon starts with the packages under `roots` that are for it, in
place of the `classic` docs, and its triggers bring other docs as it works; see
[doc-delivery.md](doc-delivery.md#packages-mode). A lemon whose packages can't be built
(no `roots`, no package for it, or for Claude Code no `classic` file to turn off) starts
in `classic`, with a warning.

`lemonaid lemon start --docs MODE` and `lemonaid place open --docs MODE` set the mode for
one lemon, and so does `docs-mode: MODE` in the frontmatter of the brief it is started
with; `--docs` wins over the brief, and the brief over `mode`. Its harness gets the mode in `LEMONAID_DOCS`, and the SessionStart hook records
it for the session, so a resume started without the variable keeps it.
`lemonaid docs mode` changes a running lemon's recorded mode; see
[doc-delivery.md](doc-delivery.md#changing-a-lemons-mode).

With `roots` set, a `classic` lemon is also given the packages and triggers that name its
group or its lead, and every other delivery is logged, as a comparison, without giving it:
see [doc-delivery.md](doc-delivery.md).

## `[codex]`

| Key | Default | Description |
|-----|---------|-------------|
| `context_doc` | `""` | The older name for [`[docs] classic`](#docs), read when that is unset. |

## `[wezterm]`

See [wezterm.md](wezterm.md).

## `[tmux-session]`

| Key | Default | Description |
|-----|---------|-------------|
| `scratch_position` | `"left"` | Which edge the scratch pane starts against: `top` or `left`. Move it at runtime with `--flip` or `F` in `lma`; that choice is remembered per tmux server. |
| `scratch_height` | `"10"` | Height of the scratch pane on top, in rows. |
| `scratch_view` | `"inbox"` | What `lemonaid tmux scratch` shows when it opens the pane: `inbox`, or `brief` for the brief of the window you pressed the key in (needs follow mode with the pane on the left; otherwise the inbox shows). A binding's `--view` overrides it. Press `i` or `b` in a brief to reach the inbox. |
| `grove_brings_follow_pane` | `false` | Summoning the grove (`prefix Space`, the grove window or popup) also shows the follow pane, in `scratch_view`, in the window you summoned it from when it isn't showing there. It never hides the pane. Ignored by terminals without a follow pane. See [tmux.md](tmux.md#showing-the-pane-with-the-grove). |
| `scratch_width` | `"45"` | Width of the scratch pane on the left, in columns. |
| `autosave_scratch_size` | `false` | In follow mode, save settled scratch pane resizes automatically. Ctrl+s remains available to save explicitly. Restart the scratch inbox after changing this setting. See [tmux.md](tmux.md#saving-the-pane-size). |
| `popup_margin` | `0` | Cells a fast tmux popup, such as the grove's, leaves clear on every side of the window. At `0` it fills the window. A printed key binding has the margin written into it, so print it again after a change. See [tmux.md](tmux.md#fast-popups). |
| `follow_scratch` | `false` | Bootstrap follow mode for new tmux servers. When the scratch pane is first toggled on a server, this determines whether follow is enabled by default. See [tmux.md](tmux.md#follow-mode). |
| `resume_window` | `0` | Legacy; shapes use `lemon_window` instead. 0-based index into a template's window list: which window to replace with the resume command when spawning a tmux session from history (`T`). |
| `codex_writable_roots` | `[]` | Directories a Codex lemon may write, in addition to the lemonaid database and state directories, which are always included. Set it to wherever your lemons write documents outside their workspace, such as a review-docs folder. Passed as `sandbox_workspace_write.writable_roots`, so it takes effect only when your `codex` template runs the `workspace-write` sandbox, and it replaces any `writable_roots` in Codex's own config. `~` is expanded. |
| `harness_window` | `resume_window` | Legacy; shapes use `lemon_window` instead. 0-based template window whose command accepts `place open --prompt`. |

### Independent session shapes and lemon presets

A shape chooses the windows of a new session. A lemon preset chooses a harness and its default arguments. Any preset or executable can use any shape:

```toml
[tmux-session.shapes.work]
windows = ["emacsclient -nw .", "", ""]
lemon_window = 1

[tmux-session.shapes.solo]
windows = [""]
lemon_window = 0

[launch]
default = "sonnet"
shape = "work"

[launch.presets.sonnet]
harness = "claude"
args = ["--model", "sonnet"]
description = "General implementation"  # optional
tags = ["code"]                       # optional

[launch.presets.codex-low]
harness = "codex"
args = ["--no-daemon", "-c", 'model_reasoning_effort="low"']
```

`windows` is a nonempty array of shell commands; an empty string opens a shell. `lemon_window` is a zero-based index, defaulting to `0`, whose command is replaced by the selected lemon. New shapes use that slot for restored sessions too, independently of the legacy `resume_window` and `harness_window` settings. The default layout's other windows also open in a session that `lemonaid restore`, `lemon resume --recreate` or `tell --wake` recreates ([tmux.md](tmux.md#bringing-lemons-back-to-work)).

Presets and shapes are the way to configure launches. A shape says where the lemon goes, a preset says what runs, and `[launch] default` and `shape` pick both when you name neither. Add a preset for each way you start lemons, pick one per launch with `--preset`, and pick its model and effort with `--model` and `--effort`.

Each preset's `harness` is `claude`, `codex` or another executable name or path, and `args` is an array of individual argument strings, defaulting to `[]`. Optional `description` and `tags` help callers scan names; they do not change launch behavior. Presets do not inherit from other presets or select a shape.

```bash
lemonaid place open feat/thing --preset sonnet --shape solo --model opus --effort high
lemonaid lemon start work:4 --preset codex-low --shape work -- --no-daemon -m custom
lemonaid lemon presets --json
lemonaid lemon presets show codex-low --shape solo --directory /path/to/work --json -- -c 'model_reasoning_effort="high"'
lemonaid place open feat/thing --preset sonnet --shape work --dry-run --json
```

`--model` and `--effort` start the lemon on that model and effort level in place of the preset's own, as the harness takes them: `--model` and `--effort` for Claude, `--model` and `-c model_reasoning_effort=...` for Codex. Lemonaid passes the values on without checking them. They work with a preset, a bare `claude` or `codex`, and [`brief handoff`](for-lemons.md#harness-handoff), but not with a legacy template, which is a shell command.

Put lemonaid options before `--`. Everything after that separator passes to the lemon as individual arguments, appended after preset defaults. Arguments remain in order, including duplicates and flags that share lemonaid option names; the harness decides whether a later value overrides an earlier one. Extra arguments on a legacy shell command are quoted and appended to its end.

Repeatable `--lemon-arg=TOKEN` is also available before the separator. Use the equals sign for tokens starting with `-`; when both forms are used, these tokens precede the passthrough tail.

`--preset NAME` requires a configured preset or legacy template. `--harness NAME` first selects an existing legacy template, then a preset, and otherwise treats NAME as an executable. If both namespaces contain a name, `--preset` selects the new preset and `--harness` preserves the old template. These two selectors are mutually exclusive. With neither, `[launch] default` selects the lemon, falling back to the legacy `default` template, or to plain `claude` when the config has no preset or template at all.

`--shape NAME` selects a new shape or uses a legacy template as a layout. With no explicit shape, `[launch] shape` applies. Without that setting, a legacy lemon keeps its own layout, while a new preset or executable uses the legacy `default` layout if present, otherwise one shell window. `lemon start` runs only the lemon command in the requested existing session window; the shape's other windows are shown for inspection and are not created.

`lemon presets show` prints the resolved shape, zero-based lemon slot, window commands and environment, including Codex startup overrides. `--directory` sets the directory used to resolve those overrides. Both start commands accept `--dry-run` to inspect the same resolution without acquiring a directory, attaching a brief or querying tmux. Their previews use the current directory, explicitly marked in the output; use `presets show --directory` to inspect another directory. A brief's default prompt is included without attaching it.

A Codex preset that passes `--remote unix://` runs its lemon on Codex's shared daemon, where the Codex app can join its Codex thread and reply to it; see [Lemons on Codex's shared daemon](codex.md#lemons-on-codexs-shared-daemon). Other Codex presets keep `--no-daemon`.

```toml
[launch.presets.codex-hosted]
harness = "codex"
args = ["--remote", "unix://", "-c", 'model_reasoning_effort="low"']
```

When what you run isn't called `claude` or `codex`, set `command` to it and `harness` to the one it starts. `command` is a single executable, so a compound such as `lemonaid claude patch && claude ...` goes in a small script on your `PATH`:

```sh
#!/bin/sh
# ~/.local/bin/claude-patched
lemonaid claude patch && exec claude "$@"
```

```toml
[launch.presets.claude]
harness = "claude"
command = "claude-patched"
args = ["--remote-control", "--thinking-display", "summarized"]
```

Lemonaid then starts the script with everything it gives `claude` itself: the docs of its [docs mode](#docs), its title as `--name`, and `--` before the first prompt. The script must pass its arguments on. With `command`, `harness` must be `claude` or `codex`.

Without `command`, `harness` is the executable, and lemonaid goes by its name. It also reads a shell script whose last command is `exec claude "$@"`, and whose only `exec` that is, as Claude. Any other program is started as an unknown harness: it gets none of the above, and `--model`, `--effort` and `brief handoff --to NAME` refuse it. Those three also refuse a script given by a relative or `~` path, which could be a different script in another directory.

Existing configuration and `--harness` names keep working. No configuration migrates automatically: add independent shapes and presets when desired, and keep old entries for callers that still use them. `lemon presets` includes legacy entries with `legacy: true`. Resume still uses the backend's `resume_command` to reopen its recorded session; `brief handoff --to NAME` can select a preset that runs Claude, Codex or OpenClaw. The handoff records the named lemon separately from its backend so the replacement can claim and accept the brief.

### `[tmux-session.templates]`

The old way to configure launches, kept for existing configs. New configs use [shapes and presets](#independent-session-shapes-and-lemon-presets) instead. See [tmux.md](tmux.md).

Name each template after the harness its `harness_window` starts, such as `claude` and
`codex`. `place open` and `lemon start` take that name as `--harness`: `place open feat/thing
--harness codex` selects the `codex` list below, and `lemon start SESSION:WINDOW --harness codex`
runs that list's `harness_window` command in another window of an existing session.

`default` is the template used when `--harness` is left out. Set it to another template's
name, as below, or give it a window list of its own. A `default` that names a missing template,
or itself, is reported when the config loads, and a launch without `--harness` then fails.

A Codex line needs `--no-daemon` or `--remote unix://` for `--brief` to work with either
command: a Codex that joins the shared app-server by itself can't be matched to its window.

```toml
[tmux-session]
resume_window = 1
# harness_window = 1  # implied by resume_window when omitted

[tmux-session.templates]
claude = [
    "emacsclient -nw .",
    "lemonaid claude patch && claude --remote-control --thinking-display summarized",
    "",
]
codex = ["emacsclient -nw .", "codex --no-daemon", ""]
default = "claude"
```

## `[tmux-window]`

| Key | Default | Description |
|-----|---------|-------------|
| `named_processes` | `[]` | Console-script or application names to show by themselves in the tmux status line when they run behind Python, Node, or another recognized interpreter. |
| `lemon_label` | `""` | A template for the label of a tmux tab whose active pane runs a Claude or Codex lemon with a brief, such as `"🍋 {name} ({model_short})"`. Its fields are `{name}`, `{slug}`, `{model}`, `{model_short}`, `{emoji}` and `{harness}`. Empty keeps every tab's usual label. See [Lemon labels](tmux.md#lemon-labels). |

For example, to show `queue-console` instead of its working-directory name:

```toml
[tmux-window]
named_processes = ["queue-console"]
```

The name may come from the interpreter's command line or the pane title. Add
`#{pane_pid}` as the final `lemonaid-tmux-window-status` argument, as shown in
[the tmux setup](tmux.md#tmuxconf-setup), for command-line detection.

## `[tui]`

| Key | Default | Description |
|-----|---------|-------------|
| `transparent` | `false` | Use ANSI colors instead of RGB, allowing terminal transparency to work. |
| `refresh_interval` | `0.33` | Seconds between checks for changes; the inbox reloads its list only when something it shows changed, and every 5 seconds regardless. |
| `card_unread_style` | `"dot"` | Card-layout unread treatment: `"dot"`, or `"bar"` for a yellow title bar and provider-coloured model badge. |
| `card_fields` | `["time", "project", "branch"]` | What a card's second line shows, in order: any of `time`, `age`, `project`, `branch` and `cwd` (see below). |
| `brief_status` | `false` | Color sessions with attached briefs by their `Status:`; cards also show brief age. |
| `mid_turn_working` | `false` | Draw a session that is mid-turn as `active` even when its brief sets a status, in the place its brief gives it (see below). |
| `brief_names_in_inbox` | `false` | Show each attached brief's name after its session name (`lemonaid HQ · BlessBar`), in both layouts. Sessions without an attached brief have none. |
| `project_name_colors` | `false` | Give project labels stable colors in both inbox layouts, chosen like tmux window labels from the generated whole-hue-wheel palette (see [Name colors](tmux.md#name-colors)) with directory overrides. Timing labels become neutral grey. |
| `active_row_color` | *(unset)* | Override the selected inbox row background with any Textual colour, applied at startup. By default, dark themes use a deeper blue; light themes keep their current highlight. |
| `inactive_row_color` | *(unset)* | The selected inbox row background while the scratch pane is not receiving keys. By default, the selected row's colour blended 70% toward the background. Has no effect outside scratch mode, where the pane cannot be asked. |
| `fold_statuses` | `[]` | Brief statuses whose sessions fold into one group at the bottom of the list (see below). |
| `group_lead_first` | `true` | Sort a group's lead, the member with the most descendants in the group, first among the group's rows, mark it with `♛`, and draw a drawn member's ancestors in that group. See [Groups](groups.md#in-the-inbox). |
| `focus_color` | `"#2bd9cf"` | The scratch pane's title bar and bottom edge while its tmux pane will receive keys. Any Textual colour; the title text turns black or white to contrast with it. |
| `grove_pan_columns` | `2` | Screen columns an arrow key moves the grove view across. |
| `grove_pan_rows` | `1` | Screen rows an arrow key moves the grove view down. |
| `grove_big_trees` | `false` | Let a zoomed block's trees grow past a grown tree's size to fill a big screen. Off, they stop at the size the grove view draws a grown tree. |
| `grove_packhouse` | `false` | Stand the lemons in no group in the packhouse at the grove's middle, each session as a bay, rather than as an ordinary block `0`. It reads more easily once there are many; turning it on or off keeps both layouts. See [the grove](grove.md). |
| `grove_number_hold_days` | `5` | How many days a group with no lemons keeps its block's number before another group may take it. `0` frees it at once. See [the grove](grove.md). |
| `grove_trees` | `"citrus"` | The [kinds of tree](grove.md#kinds-of-tree) the grove grows: `"citrus"`, `"fir"`, `"spruce"`, `"pine"`, `"cypress"`, `"cedar"`, `"christmas"` for a mix of the conifers, or a list of these. The grove follows an edit without a restart. |
| `grove_first_block` | `0` | The number of the block holding the lemons in no group (or the packhouse), `0` or `1`. The groups are numbered from the next one, and the inbox's keys follow. See [the grove](grove.md). |
| `grove_pulse_seconds` | `4.5` | Seconds a working lemon's pulse takes in the grove, from rest to darkest and back; at least `0.5`. A shorter pulse redraws more often, up to 20 times a second, so it stays smooth. |
| `grove_window_cover_share` | `0.1` | How much of the terminal's window the [grove window](grove.md#where-the-window-opens) must cover to count as over it, from `0` to `1`. Over it, the window covers the terminal on each summon and hides after a jump; moved away, it stays where you left it and stays up. |
| `grove_window_opacity` | `1.0` | How solid the [grove window](grove.md#the-grove-window-macos)'s background is, from `0.2` to `1`. `1` hides the terminal under it; lower values let it show through. |
| `grove_window_paths` | `false` | Whether the [grove window](grove.md#using-it) draws footpaths from the tree a lemon's parent stands on to the tree the lemon stands on, until the `\` key there shows or hides them; each window or browser then keeps its own choice. |
| `grove_window_crowns_on_top` | `true` | Whether the [grove window](grove.md#the-grove-window-macos) draws tree crowns over the text blocks. A hovered text block still comes to the front. `false` draws the text blocks over the crowns, as the terminal grove does. |
| `unread_half_life_hours` | `2.0` | Hours a lemon's age color takes to fade halfway from lime to deep sea blue, in the stand, the grove and the inbox's time column. It is three quarters of the way after twice that, and so on. |
| `status_pulse_seconds` | `10.0` | Seconds a status's badge pulses in the brief view's top line after a lemon's brief enters that status. `0` turns it off. |
| `grove_flip_key` | `";"` | The key that flips a zoomed block's lemon lists from names to branches, models and context use, and the grove view's tree tags to each tree's stats. Any key but a letter, a digit, `.`, `/`, `?`, `\`, space, `escape`, `enter`, `backspace` or `tab`; name a non-printing key as Textual does, such as `"f5"`. |
| `grove_flip` | `"hold"` | `"hold"` shows the other page while the key is held and flips back about 0.3 seconds after its repeats stop; a tap shows it for 0.6 seconds. It relies on key repeat, since terminals under tmux never report a key's release. `"toggle"` flips on one press and back on the next. |
| `grove_select_key` | `"tab"` | The key that enters the grove's select mode, and leaves it again (as `esc` does). Any key but a letter, a digit, `.`, the flip key, `/`, `?`, space, `escape`, `enter`, `backspace`, a key that moves the view (an arrow, with or without `shift`, `home`, `shift` or `alt` and a digit); name a non-printing key as Textual does, such as `"f6"`. |
| `unfocused_dim` | `"off"` | Fades the whole inbox while its tmux pane is not selected (the same signal as `focus_color`). `"dim"` adds the terminal's faint attribute. A number from 1 to 99 (`unfocused_dim = 30`) instead blends each foreground colour that percent toward the background, so `30` is light and `60` strong. Backgrounds are never painted, so hues, `transparent` and RGB colours stay as they are; with `transparent = true` the blend goes toward black. Off by default so existing setups look the same. Scratch pane only; no effect outside tmux. |
| `double_activate_focus` | `false` | A single click, `o` or `Enter` on a lemon row shows that lemon in the main pane and leaves keyboard focus in the inbox; activating the same row again within `double_activate_ms`, or activating a lemon that is already shown beside the inbox, moves focus to the lemon. Group headers are unaffected. Needs the tmux scratch pane in follow mode (see [Behavior in follow mode](tmux.md#behavior-in-follow-mode)); with WezTerm, cmux, or tmux without follow, a pane cannot be shown without focusing it, so every activation takes focus as usual. |
| `double_activate_ms` | `400` | The window, in milliseconds, in which a second activation of the same row counts as a double. |
| `show_loop_stalls` | `false` | Show in the status line the longest the inbox's event loop was blocked in the last minute (`loop stall: 920 ms`). Every stall over 100 ms is logged with where the loop was, `loop blocked 920 ms in inbox.presence._harness_ttys -> subprocess.run`, whether or not this is on. |
| `notes` | *(unset)* | A Markdown file to show under the sessions when they are cards (see below). |

With `brief_status = true`, a card whose session has an attached brief is drawn
from that brief. A brief without a status is drawn as its lemon's own state
(`docs/brief-status.md`): `active` while it is mid-turn, `idle` between turns,
and `deaf` or `dead` when a message sent to it would not be read.

- `alert` fills the headline red, `blocked` yellow, `merge` green, `approve`
  purple, `outside` brown, `done` blue, and `running` teal. On each, the model
  label becomes a badge in its provider colour.
- A read `idle` card is dimmed. An unread one is not.
- The age line names the status and how long it has held it: `idle 1h` (since
  the lemon's last turn ended), `active just now`, `done 1m ago`, `blocked 2h
  ago`. A set status counts from when lemonaid first saw it, so edits to `## Now`
  or to the file by anything else don't reset it.
- `active` keeps the ordinary read style.
- `deaf` or `dead` comes before the age in red, on a card with a status other
  than `done` too: a `blocked` lemon that has exited will not see the answer.
- Under the name and location come the first line of `Needs` from `## Now`,
  with its label (`Needs you: ...`) in the attention colour, then the age line,
  then, for `running`, the first line of `Running`, and for
  a brief without a status between turns, the first line of `Waiting on`.
- Unread is always the dot, even with `card_unread_style = "bar"`: the bar is
  only for cards without a brief.
- With `mid_turn_working = true`, while a read session is mid-turn, its card
  is drawn as `active` whatever its brief says, except `running`: no status
  fill and no `Needs` line, with the brief's status in its status color in the age line
  (`blocked 3m ago`). Its brief view still shows the need and its
  questions, dimmed, and `a` still answers them. The card keeps the place in the list, and the fold, that its brief's
  status gives it, so a lemon doesn't jump around as its turns start and end.
  The brief's status applies again when the turn ends. A lemon rewrites
  `Status:` late in a turn, so this keeps a lemon already working on your
  answer from still reading `blocked`. A turn whose transcript has been
  silent for 20 minutes counts as over. Off, cards ignore turns entirely.

In the column layout, an `alert` row fills red, a `blocked` row amber (deeper
than the header's unread yellow), a `merge` row green, an `approve` row purple, an `outside` row brown, a `done` row blue, and a `running` row teal, with
the model as the same badge, and a read `idle` row dims. The bar that
marks the current session keeps its own colour. Rows carry no age, `Needs`, `Running` or
`Waiting on` lines; there is no room for them.

Sessions without an attached brief look the same whether or not this is set.
Sessions sort by brief status in both layouts either way; see
[Session order](inbox.md#session-order).

```toml
[tui]
brief_status = true
```

### Folding sessions by brief status

`fold_statuses = ["idle"]` takes read sessions whose attached brief sets no
status out of the list, between turns, and shows one line at its bottom in their
place: `▸ idle (4) · w to show`. A lemon comes out while it is `active`, as it
used to when it set `working`, and while it is `dead` unless that is listed too.
A lemon marked `deaf` never folds, even when `deaf` or its manual status is listed.
A `done` lemon is never marked `deaf`, so it folds as listed.
`waiting` and `working`, from before lemonaid derived them, mean `idle` and
`active`. `w` (the `fold` key) opens the fold, restoring those
sessions in their usual order, and closes it again. A folded session in a
group stays hidden in its group instead, and still counts on the line; see
[groups.md](groups.md#in-the-inbox). It works the same in the
column layout and the sidebar.

A folded session comes back into the list while it is unread or while its tmux
pane is focused, and a pinned session never folds. When focus moves away, the
session folds again on the next refresh, unless the cursor is on its card: then
it stays until the cursor leaves. Focusing the pane of an archived lemon
whose harness is still running brings it back from history, read; a lemon
started there since the archived one last notified is a different lemon, and
brings nothing back. Any status can be listed; the default folds nothing.

```toml
[tui]
fold_statuses = ["idle"]
```

### Attention mode

`!` (the `attention` key) turns attention mode on and off in the inbox. With it on, a lemon keeps a row only when it needs you or is running:

- its brief Status has `attention = true` (see [Brief statuses](#brief-statuses)), by default `alert`, `blocked`, `merge`, `approve` and `running`;
- it is pinned, marked `deaf`, or its pane is focused;
- the cursor is on its row: it keeps the row until the cursor moves off it, so a lemon whose status changes while you look at it doesn't vanish, and neither does one you found with a search;
- it is an ancestor of a lemon drawn in the same group, such as a lead above its child, while [`group_lead_first`](#tui) is on.

Everything else folds, unread or not: `outside`, `done`, idle, active, dead, and lemons without a brief. The aim is a list short enough to need no scrollbar. Its rule replaces `fold_statuses` while it is on. An [`[inbox] arrange`](arrange.md) program still decides over both.

In place of the fold line at the bottom, one line at the top of the list counts every lemon by status. Each count is the badge its group header draws, the status's glyph and number in its color (by default `!` alert, `?` blocked, `N` running, `m` merge, `✓` approve, `o` outside, `d` done), in the same column as on the group bars. Lemons without one of those statuses share one dim `○` count, at the left with the `w` hint:

```
 ○11   w shows all                          ?1  N1          r4  d6
```

Where the group bars pack their badges instead, as in a narrow sidebar, the line packs too: the statuses that keep a row, a divider, then the ones that fold, and a shorter hint.

`w` opens the fold as usual. A group with nothing that keeps a row keeps its header and counts. Clicking a status badge on a group's header opens the [grove](grove.md) zoomed into that group's block, to see its folded lemons. Typing a lemon's grove key still switches to it while its row is folded. Typing a block's digit shows that block's lemons alone, folded ones included, until you finish the key or back out. The grove is unchanged.

Lemonaid saves the choice in `inbox.json` in its state directory, so it survives restarts. It starts off; there is no setting that turns it on.

```toml
[[brief.statuses]]
name = "running"
attention = false  # running lemons fold too
```

With `card_unread_style = "bar"`, an unread card without a brief (see above)
drops the dot and paints its first line instead. The selector and title use a lemon-yellow background with
black text; the model label uses its provider colour as the background, with
one coloured space on each side. Session emojis appear at the right end of the
second line, just before the pin marker when present. A green selected-session
bar remains green.

```toml
[tui]
card_unread_style = "bar"
```

A card's second line says where a session is working. By default that's the
time of its last message, its project, and its branch. The project is the
`[[places.roots]]` entry its cwd sits under, named by the root's `name` or its
directory. A [per-root `project_name` hook](#project-names-within-a-root) can
replace that label. The `Area:` from its brief follows if it has one
(`my-monorepo: apps/checkout-flow`). Outside every root, the project is the
cwd's directory name. With no root and no branch either, the line shows the
cwd as before. When the line doesn't fit, the branch is cut first, then the
area, and then the time is dropped, so the project's name stays whole wherever
it fits on its own.

### Group colors

A group's header fill and rail take a color from the same generated palette as project labels (see [Name colors](tmux.md#name-colors)). Headers use contrasting black or white text and show a status-colored symbol badge with a count per represented brief status (see [Groups](groups.md)). Each group starts from the slot its name hashes to. Groups are taken in name order, and one whose slot is within a perceptual distance of 0.08 (OKLab) of a color already given out moves to the nearest slot that isn't, so no two groups share a look. Unless you choose one, nothing is stored: the colors depend only on the current set of group names.

Choose one with `lemonaid group color webapp "#e0a227"` (or a CSS name such as `teal`), or `C` on the group in the inbox. It's stored in the database, not the config, since it describes this machine's groups. It is drawn at once without a restart, keeps its group when renamed, and the other groups keep clear of it. `lemonaid group color webapp --clear` forgets it.

An older `[tui.group_colors]` table is no longer read. The first run of this version copied its colors into the database, for groups that existed then and had no saved color.

Set `project_name_colors = true` to color each project label with the same
selection used by tmux window labels: a stable hash into the generated palette,
with the same named directory overrides. The same name keeps the same color
across runs; this applies to the project label, not the area or cwd fallback.

The `age` field puts the brief's age on this line instead of a line of its own:
`waiting 2 days` or `updated 40m ago`, with `(stale)` when it applies. A card
without a brief shows the time there. Unlike the time, the age is never dropped
to make room: on a card too narrow for both, the project is cut instead.
When a session is working mid-turn, the brief's held status keeps its status
color both on its own line and before an inline age.

```toml
[tui]
card_fields = ["age", "project", "branch"]
```

| Default | With `age` |
|---|---|
| ![age on its own line](images/inbox-card-age-line.png) | ![age on the second line](images/inbox-card-age-field.png) |

The column layout's directory column shows the project too, under a
`Project` header, while `card_fields` includes `project`. History and the
snoozed list keep the cwd.

```toml
[tui]
card_fields = ["project", "branch"]   # drop the time, which mostly repeats the brief's age
```

| Default | Without `time` |
|---|---|
| ![time, project, branch](images/inbox-card-fields-time.png) | ![project, branch](images/inbox-card-fields-no-time.png) |

An unknown name is skipped with a warning when the config loads.

### Notes under the sessions

`notes` names a Markdown file that stays in view under the cards in a sidebar,
for anything you want in sight while you work: key hints while you learn tmux,
a checklist, a reminder. Give an absolute path or one that starts with `~`. A
relative path is read from the directory `lma` started in.

```toml
[tui]
notes = "~/.config/lemonaid/notes.md"
```

```markdown
**tmux** · prefix is `Ctrl-b`

- `c` new window · `n` next · `w` pick
- `%` split side by side · `"` stacked
- `z` zoom pane · `[` scroll, `q` to stop
```

- The notes take the height of their content, up to 40% of the space under the
  title bar. Longer notes scroll inside their panel with the mouse wheel; the
  panel never takes keyboard focus, so the keys keep acting on the list. Cards
  size themselves to the rest.
- An edit to the file shows on the next refresh. You do not need to restart
  the pane.
- `N` hides the notes and shows them again. The key is bound only when
  `notes` is set. A restarted pane shows them again.
- A top strip, which has columns rather than cards, never shows the notes. A
  brief that replaces the sidebar hides them until the inbox comes back.
- A path that cannot be read shows `No notes at` and the path.

### `[tui.backend_labels]`

Override the label shown for each backend in the session list when its model is not yet known. Keys are backend names (`claude`, `codex`, `openclaw`); values are any string. Claude, Codex, and OpenClaw default to `Anthropic`, `OpenAI`, and `🦞`; unknown backends display their name as-is.

```toml
[tui.backend_labels]
claude = "Claude"
codex = "Codex"
openclaw = "🦞"
```

When the session transcript names a recognized model family, its friendly name and version replace the backend fallback: for example, `Opus 5.5`, `Fable 5.6`, or `Sol 5.6`. Labels are right-aligned and use the provider's color.

### `[tui.context_threshold]`

Show how much context each Claude, Codex and OpenClaw lemon has used, before its model label: `42%  Opus 5.5`. The number is a percentage of the threshold you set, not of the model's whole window, so 100% means the lemon has reached the point you care about. Its colour runs from deep purple at 0% through blue, green and yellow to red at 100%, then on to magenta. On a row or card filled by brief status, the colour becomes the background of the reading and one cell of padding on each side, as the model label becomes a badge. The two cells between them are always there, so the number sits in the same place on a filled row as on a plain one.

Nothing is shown unless you configure it. Keys are a backend (`claude`, `codex`, `openclaw`) or an exact model id as its transcript records it (`claude-opus-5-5`, `gpt-5.6-sol`); a model's entry wins over its backend's, and a backend with neither shows no reading. Each value is a share of the window, as a string like `"50%"`, or a number of tokens, written as `650000`, `"650k"` or `"0.65M"`. A quoted number with no unit is ignored with a warning, since `"50"` could mean either. `0` hides the reading. Configuring any entry widens the model column by five cells.

```toml
[tui.context_threshold]
claude = "50%"
codex = "0.65M"
openclaw = "80%"
"claude-haiku-5-5" = "80%"
```

What each harness reports:

- **Codex:** the `PostModelRequest` hook gives the tokens the last request sent. Codex reports no context window, so a Codex row keeps any window an earlier version recorded and otherwise shows the count alone.
- **Claude:** the transcript gives each request's input tokens, including cached ones, but not the window. `lemonaid-claude-statusline` saves the window Claude Code passes it, per session, under the state directory. Without that statusLine command, a share like `"50%"` has no window to apply to and the row shows nothing; a token count still works.
- **OpenClaw:** the gateway's session list gives each conversation's model, its window, and the context its latest request used. `lemonaid openclaw observe` records them each minute, so an OpenClaw row can trail its conversation by that much.
- OpenCode rows show no reading.

The reading is the newest request's input, so it updates when the lemon next calls the model, and drops after a compaction or `/clear`.

### `[tui.keybindings]`

The `[tui.keybindings]` option `hide = "H"` toggles the selected lemon's
`Hidden: yes` brief annotation. Set it to `""` to disable the key.
`save_size = "ctrl+s"` accepts the resized scratch pane size; it names one key,
including its modifiers.

`answer_yes = "Y"` immediately sends `Yes, approved` for the selected brief question.
`search = "/"` opens inbox search with archive matches below a divider, and filters history.
See [keybindings.md](keybindings.md) for the other keys and conflict warnings.

## `[brief]`

| Key | Default | Description |
|-----|---------|-------------|
| `pr_state` | `""` | Shell command that prints a PR's state for `{ref}`; unset shows PR numbers without a state. |
| `pr_url` | `""` | Shell command that prints a PR's URL for `{ref}`, so `brief pr add` takes a number; unset, it needs the URL. |
| `name` | `""` | Shell command that prints a new lemon's name; unset uses a random two-word WordyBin. |
| `child_name_command` | `[]` | Local command as an array of arguments for `--semantic-name`. |
| `child_name_callers` | `[]` | Exact Brief-IDs allowed to use `--semantic-name` for their own children. |
| `name_idle_days` | `14` | Days a lemon's brief can sit idle, with no live session, before a new lemon may take its name; `0` never frees one. |
| `archive_idle_days` | `14` | Days a brief can go unused before the scout host's daily sweep moves it and its mailbox to `~/.lemons/attic/YYYY-MM/`; `0` never sweeps. In use means a live session or harness, a Status that waits on someone (`blocked`, `alert`, `merge`, `approve`, `outside`, `running`), or within the window: created, Status changed, session activity, attached, or a message in its mailbox. `place toss` archives the briefs of the lemons it ends at once. Only a brief the database records is ever archived, so a run against a database that has never recorded those briefs moves none. |
| `archive_sweep_max` | `20` | The most briefs one daily sweep may move. A sweep that finds more moves none and says so in the inbox, with the command that lists them; `0` never limits it. |
| `vaults` | `[]` | Obsidian vault directories; a bare `.md` path under one opens in Obsidian. |
| `responsible_parties` | `[]` | Who a new top-level brief's `responsible-parties` names; unset is the account's full name. A child copies its parent's. |
| `statuses` | the defaults below | The Status words lemons may set; see [Brief statuses](#brief-statuses). |

A lead can opt in with `lemonaid lemon start --brief FILE --parent self --semantic-name`
or `lemonaid place open KEY --brief FILE --parent self --semantic-name`. The flag
also works on `lemonaid brief new --child --semantic-name TITLE`, which uses the Goal
from its rendered template when there is one. A saved Brief-ID is reused. Existing
name hints take precedence. Without the flag, ordinary naming rules apply.

The command receives a JSON object with `title` and `goal` on stdin and prints one
eight-letter pair per line, most preferred first. Lemonaid skips held names and
uses its usual allocator when no candidate is available or the command fails.
Point the command at a trusted local program and keep private model files outside
the checkout.

The brief popup and sidebar run `pr_state` for each `PR #N` or pull-request URL
in a brief (up to three), in the lemon's place, so a bare number resolves against
that directory's repository. `{ref}` is the number or URL, shell-quoted. The
first word printed must be `open`, `draft`, `merged` or `closed`; anything else,
a non-zero exit, or more than 5 seconds shows no state. lemonaid knows nothing
about the forge, so any tool works. With GitHub's `gh`:

```toml
[brief]
pr_state = "gh pr view {ref} --json state,isDraft --jq 'if .isDraft then \"draft\" else (.state | ascii_downcase) end'"
```

The popup runs it once per open. The sidebar re-renders on a timer, so it caches
each answer for two minutes and fetches in the background.

`pr_url` turns the number given to `lemonaid brief pr add` into the URL its row
links to. It runs in the caller's directory, with `{ref}` the shell-quoted
number, and the first word printed must be a pull-request URL. With `gh`:

```toml
[brief]
pr_url = "gh pr view {ref} --json url --jq .url"
```

`name` names new lemons: the part of a Lemon-ID before the dot, and the name a
lemon signs with. It runs in the caller's directory each time lemonaid needs a
name, including again when the one printed belongs to another lemon, so it
should print a different name each run. The first word printed is the name; it
must be letters, digits, `_` and `-` only. A first letter in lowercase is capitalized, and a
name with no letter to capitalize is refused, so a name never looks like a slug. A non-zero exit, nothing printed,
another character, or more than 5 seconds stops the brief from being created.
With `name` set, `brief id --set` takes any such name, capitalized the same way. Name words
(`--name-words`, or a parent's `Name words:` line) come before `name`; it runs when
they give no free name.

```toml
[brief]
name = "shuf -n1 ~/.config/lemonaid/names.txt"
```

`vaults` lists Obsidian vault directories. A bare path to a `.md` file under one,
written from `~` or in full, becomes an `obsidian://open` link to that note, using
the directory's name as the vault name, as Obsidian does. With none configured,
such paths stay plain text; bare URLs are shortened either way.
[`lemonaid terminal vault-links`](vault-links.md) makes the same paths
clickable in a terminal.

```toml
[brief]
vaults = ["~/notes", "~/work/kb"]
```

`summary_open` lists the statuses whose brief shows its `## Executive Summary of Results`
expanded (default `["done", "merge", "approve", "outside"]`). Any other brief shows it collapsed
to one line, which `brief show` writes as `▸ Executive Summary of Results` and the inbox view
draws as a collapsed section you can open. A collapsed summary of at least `summary_long`
characters (default 300) adds its length to that line, since that much text is rarely a
placeholder.

```toml
[brief]
summary_open = ["done", "merge", "approve"]
summary_long = 500
```


### Brief statuses

Every status says the next move isn't the lemon's own; a brief with no status is the lemon's to move. `done` is built in, ends the work, and can't be changed. The other words are defaults that `[[brief.statuses]]` entries change, or add to; `lemonaid brief statuses` prints the result.

| Field | Meaning |
|---|---|
| `name` | The word: a lowercase letter, then letters, digits, `-` or `_`; required. Naming a default changes only the fields given. |
| `description` | When to use it, shown by `lemonaid brief statuses` and `brief status --help`. |
| `color` | Its fill, and its text on dark and light backgrounds, as `#rrggbb`; required for a new word. `fill`, `text` and `text_light` set those apart, and `on_fill` is the text drawn on the fill (default white). |
| `glyph` | One character for its group-header badge; default its first letter. |
| `rank` | Its place in inbox and grove order, lowest first. The defaults run 10 (`alert`) to 60 (`outside`); a new word defaults to 500. |
| `attention` | Keep its lemons as rows in [attention mode](#attention-mode). |
| `yours` | It is the user's move: lemonaid reminds the lemon to keep it true, and names it before a `place toss`. |

```toml
[[brief.statuses]]
name = "waiting-on-vendor"
description = "an outside party owes a reply; say who under `### Waiting on`"
color = "#8d6e63"
glyph = "v"
rank = 65

[[brief.statuses]]
name = "outside"
attention = true
```

## `[inbox]`

| Key | Default | Description |
|-----|---------|-------------|
| `auto_read` | `[]` | Regexes; a finished turn whose final message matches one leaves its session read. |
| `close_search_on_switch` | `true` | Clear inbox search and restore the full list after Enter successfully switches or resumes a session. Set to `false` to keep the query and search results. Failed switches and resumes keep search open. |
| `day_starts` | `"06:00"` | Local time a lemon's day starts; its first turn at or after it is told the date. |
| `snooze_day_starts` | `"09:00"` | Local time a snooze of a day or more ends; not related to `day_starts`. |
| `snooze_presets` | `["30m", "3h", "1d", "4d"]` | The snooze picker's presets, in the `S` key's syntax. |
| `arrange` | `""` | A program `lma` keeps running to order its list and choose what folds; see [arrange.md](arrange.md). |
| `ungrouped_first` | `true` | Show ungrouped lemons above group headings, after ungrouped pins. Set `false` to put them below groups. |
| `arrange_may_fold_unread` | `false` | Let the arranger fold unread sessions, which otherwise stay in the list. |
| `stall_minutes` | `15` | Minutes a lemon may sit idle on a PR it owes the next move on before its card says "stuck" and `lemon doctor --stalls` lists it. |

When a lemon's turn completes, lemonaid normally marks its session unread. If the
final assistant message of that turn matches one of the `auto_read` patterns,
the session is marked read instead. Patterns match from the start of the message
(Python `re.match`, after leading whitespace), so a convention such as ending
routine turns with a marker line works:

```toml
[inbox]
auto_read = ['^\(quiet\)', '^Nothing new']
```

- Only turn completion consults the patterns. A permission prompt or a question
  from the harness is always unread.
- A turn whose final message can't be found stays unread.
- The session is marked read, never archived or hidden.
- A session you mark unread stays unread until a later turn ends with a match.
- An invalid pattern is skipped with a warning on stderr when the config loads.

Claude sessions are read from the Stop and `idle_prompt` hooks (the final
message comes from the transcript), Codex from `notify`'s
`last-assistant-message`, OpenCode from `session.idle`, and OpenClaw from the
transcript watcher. `lemonaid for-lemons auto-read` lists the configured patterns, so
lemons on the machine can learn the convention.

`day_starts` sets when a lemon's day begins. Its first turn at or after that
local time is told the time, weekday and date in one line, and later turns that
day are not. A lemon working from 11pm to 2am hears it once that evening, then
again at its first turn after 06:00. Give an `"HH:MM"` string or a TOML local
time; anything else is reported and 06:00 is used.

```toml
[inbox]
day_starts = "07:30"
```

`snooze_day_starts` is when your own day starts, for snoozing. A snooze in days
or weeks counts mornings at this time: `1d` ends at the next one, so it wakes at
09:00 today if you snooze at 02:00 and 09:00 tomorrow if you snooze at 23:00.
`4d` ends at the fourth, `1w` at the seventh, and `1.5d` counts two mornings.
`morning` is the same as `1d`. Minutes, hours, and anything under a day are
exact. It applies to the TUI picker and to `lemonaid inbox snooze`, and takes
the same formats as `day_starts`.

`snooze_presets` lists what the picker offers below its duration box, in order.
Each entry is anything you could type there; the picker labels it from the
duration (`30 minutes`, `Tomorrow morning, Sat 09:00`, `4 days, Tue 09:00`). An
entry it can't read is reported and skipped, and a list with none left gives the
defaults.

```toml
[inbox]
snooze_day_starts = "08:30"
snooze_presets = ["15m", "1h", "1d", "1w"]
```

### `[inbox.openers]`

Commands Enter may run for a row that names a file, by name: a row with metadata `{"opener": "<name>", "path": "<file>"}` runs that command with `{path}` filled in, and `{under}` with the lemon the row is drawn under (empty for none), and falls back to its `open_uri`. Each command must use `{path}`; no shell runs it. See [inbox rows for a lemon](inbox-items.md).

```toml
[inbox.openers]
editor = "my-editor open {path} --focus"
```

## `[[skills.sources]]`

Directories of skills for `lemonaid skills install` besides lemonaid's packaged ones; see [skills](skills.md#skills-from-other-sources).

| Key | Description |
|-----|-------------|
| `name` | The source's name in `skills list`; not `lemonaid`. |
| `path` | The directory. |
| `command` | A command that prints the directory. |
| `fetch` | A command that fills `{dir}`, a directory lemonaid keeps for the source, run when it doesn't exist yet. |
| `update` | With `fetch`: a command run on `{dir}` by `skills install --update`. |

Each entry has exactly one of `path`, `command` and `fetch`. No shell runs the commands.

## `[[places.roots]]`

Each root declares the shell commands that acquire and release directories under one path; [places.md](places.md) describes them all.

```toml
[[places.roots]]
path = "~/play/lemonaid-wt"
name = "lemonaid"
```

| Key | Default | Effect |
|-----|---------|--------|
| `open_prs` | unset | Shell command printing `<branch> <number> [url]` lines for open PRs; an optional HTTP(S) URL makes the number a terminal hyperlink. Inbox lookups run off the UI thread and refresh every three minutes. |
| `name` | the root's directory name | The default project label for sessions under this root. |
| `project_name` | unset | Shell command mapping `{dir}` to one project name for inbox rows. |
| `claude_trust` | `false` | Lets Claude trust every directory under this root: `lemon move` records Claude's folder trust for a Claude lemon it moves into one, instead of refusing. Any lemon can move itself, so set it only where you would accept the prompt anyway. See [lemon-move.md](lemon-move.md#requirements). |

### Project names within a root

Set `project_name` on a root to name projects inside it. The innermost matching
root owns the lookup. The command runs in that root's directory; `{dir}` is the
session's absolute working directory, shell-quoted as one argument. Emit one
non-empty line containing the project name, without terminal formatting.

```toml
[[places.roots]]
path = "~/work/my-monorepo"
name = "my-monorepo"
project_name = "python3 ~/.local/bin/project-name.py {dir}"
```

For example, save this as `~/.local/bin/project-name.py` to return the nearest
ancestor with a `pyproject.toml`, relative to the nearest ancestor containing
`.git` (a file or directory). It skips that checkout's top-level `pyproject.toml`.

If no project is found below the checkout top, it uses the first directory
component under the configured root as a project prefix. For a checkout at
`billing/topic`, it looks for `*/billing/pyproject.toml` inside that checkout and returns
its project directory, such as `libs/billing`; without a match, it returns `billing`.
The `main` checkout returns nothing when no project is found. This layout policy
lives in the user's script; lemonaid runs it as an opaque command.

```python
import sys
from pathlib import Path

root = Path.cwd().resolve()
directory = Path(sys.argv[1]).expanduser().resolve()
chain = [directory, *directory.parents]
top = next((p for p in chain if (p / ".git").exists()), None)
if top is not None:
    nearest = next((p for p in chain[: chain.index(top)] if (p / "pyproject.toml").is_file()), None)
    if nearest is not None:
        print(nearest.relative_to(top))
    elif root in top.parents and top.relative_to(root).parts[0] != "main":
        prefix = top.relative_to(root).parts[0]
        project = next(top.glob(f"*/{prefix}/pyproject.toml"), None)
        print(project.parent.relative_to(top) if project else prefix)
```

A result such as `tools/obsidian-relay` replaces `my-monorepo` in both inbox
layouts, history, and snoozed rows. A brief's `Area:` still follows after a colon;
`project_name_colors` uses the hook's name. Brief documents keep their own labels.

Lookups run off the UI thread, one at a time, at most once per cwd per inbox
process, with a five-second timeout. While pending, or after empty output,
multiple names, decoding errors, or command failure, the row keeps its root
label. Failures are logged and cached too. Restart the inbox to repeat lookups;
there is no on-disk cache. `inbox list` does not render project labels and does
not call the hook.

## Environment variables

| Variable | Effect |
|----------|--------|
| `LEMONAID_DB` | Path to the inbox database, replacing `~/.local/share/lemonaid/lemonaid.db`. A second `lma` pointed at its own file cannot archive rows in your real inbox, which is what makes demos and experiments safe - `scripts/demo-inbox.py` uses it. |
| `LEMONAID_CONFIG` | Path to the config file, replacing `~/.config/lemonaid/config.toml`. |
| `LEMONAID_STATE_DIR` | Directory for scratch-pane and back-location state, replacing `~/.local/state/lemonaid`. |
| `LEMONAID_LEMONS_DIR` | Home of briefs and mailboxes, replacing `~/.lemons` (see `docs/home.md`). |
| `LEMONAID_LEGACY_BRIEFS_DIR` | The older home that `lemonaid home migrate` moves, replacing `~/.brief-lemons`. |
| `LEMONAID_BRIEFS_DIR` | One directory of briefs, replacing the home's `brief/`. Pins it: `home migrate` refuses while it is set. |
| `LEMONAID_MESSAGES_DIR` | Root of the lemon mailboxes, replacing the home's `mailbox/` (`<briefs dir>/mailbox` when `LEMONAID_BRIEFS_DIR` is set). |
| `LEMONAID_CHANNEL` | The channel `lemonaid tell` sends from and the `lemonaid mailbox` commands read for, ahead of the harness session id or tmux pane. |
| `LEMONAID_LOG` | Path of the shared log, replacing `/tmp/lemonaid.log`. The test suite sets it, so test runs stay out of the real log. |
| `LEMONAID_SANDBOX` | The directory of a `scripts/sandbox` run, which sets it. lemonaid then delivers messages and watch batches only to a session started with the same value, and types only into terminals whose socket is in that directory. |
| `LEMONAID_DEBUG` | `1` turns on debug logging in the hook entry points. |
| `LEMONAID_LOG_FILE` | Path to write those debug logs to. |

`scripts/sandbox` sets the first seven and `LEMONAID_SANDBOX`, plus a private tmux socket, to run a checkout against a snapshot of your state without touching the real one.

## `[watch.pr]`

`lemonaid watch pr --comments` includes outdated and resolved review threads by default.

| Key | Default | Description |
|-----|---------|-------------|
| `skip_outdated` | `false` | Skip comments in review threads GitHub marked outdated. |
| `skip_resolved` | `false` | Skip comments in resolved review threads. |
| `link_nudge` | `true` | Watch every PR a brief links to for its merge or close, and ask the lemon then whether the link is still relevant (see [watch](watch.md#prs-a-brief-links-to)). `false` watches only `### PRs` rows and `watch pr` lines, and their merge or close events ask nothing. |
| `trusted_commenters` | `[]` | Commenters whose comments are labeled `trusted`, so a lemon may act on them on a PUBLIC repo even when they are not owners, members or collaborators. Write each as `host/login`, such as `github.com/alice`, so the same name on another forge is a different entry; any other form is ignored with a warning. On github.com, matching ignores case, as GitHub does: logins are unique regardless of case. |
| `no_wait_checks` | `[]` | Regexes over `<context>: <description>` of a commit status. A status in state `FAILURE` or `PENDING` that matches one counts as skipped, so a check that waits on a person (such as an approval label) is neither a CI failure nor a check still running. A pattern that does not compile is ignored with a warning. |

```toml
[watch.pr]
skip_outdated = true
skip_resolved = true
link_nudge = false
trusted_commenters = ["github.com/alice"]
no_wait_checks = ['^review-policy: .*Waiting for \S+ to apply the \S+ label$']
```

`--skip-outdated` and `--skip-resolved` override the respective config setting to true.
`--no-skip-outdated` and `--no-skip-resolved` override it to false for one wait.
These filters do not affect submitted review bodies or PR conversation comments.

## `[watch]`

| Key | Default | Description |
|-----|---------|-------------|
| `github_debounce` | `600` | Seconds GitHub reads must keep failing, with none succeeding, before a lemon is told once that GitHub can't be reached. Only time the computer is awake counts, and a sleep of over 30 seconds starts the count over. The lemon hears again once the connection has held for 30 minutes. |
| `reconcile` | `true` | Whether `lemonaid watch reconcile` runs, including the pass the first command after an install starts. `false` turns both off; scouts still start from the Stop check, SessionStart, `tell` and the inbox. See [watch](watch.md#reconciling-scouts). |

## `[[watch.doc.plugins]]`

The commands that read comments in documents for `watch doc`, in order. Without an entry, Relay Comments is the only plugin; a list replaces it, and `[watch.doc] plugins = []` turns every plugin off. See [document plugins](doc-plugins.md) for the protocol.

| Key | Description |
|-----|-------------|
| `name` | Keys the plugin's reported threads in each waiter's cursor. |
| `command` | The plugin, split as a shell would split it; no shell runs it. A bare name installed beside lemonaid is found there. |

```toml
[[watch.doc.plugins]]
name = "relay-comments"
command = "lemonaid-relay-comments"
```

## `[[watch.sources]]`

The plugins `lemonaid watch <name>` follows things outside lemonaid with, such as Slack threads. Without an entry, Slack is the only source; a list replaces it, and `[watch] sources = []` turns every source off. Each plugin gets the config file's top-level table named for it (`[slack]`). See [watch sources](source-plugins.md) for the protocol.

| Key | Description |
|-----|-------------|
| `name` | The word after `lemonaid watch`, and the command `lemonaid <name>` that runs the plugin's own commands. Lowercase letters, digits and dashes; not one of lemonaid's own `watch` subcommands. |
| `command` | The plugin, split as a shell would split it; no shell runs it. A bare name installed beside lemonaid is found there. |

```toml
[[watch.sources]]
name = "slack"
command = "lemonaid-slack"
```

## `[watch.roles.<role>]`

`lemonaid watch --self` wakes a lemon for a PR's events by its role on that PR: `author`, `reviewer`, `parent` or `mention` (see [watch](watch.md#roles)). `wake` replaces a role's whole list of event kinds: `state`, `head`, `ready`, `draft`, `decision`, `comments`, `conflict`, `ci-failed`, `ci-passed` and `ci-green`. An unknown role or kind is a warning, and the default list stands.

```toml
[watch.roles.parent]
wake = ["state", "conflict"]
```

## `[messages]`

```toml
[messages]
autoresume = "on"  # "off", "claude", or "codex"
autoresume_max = 3  # starts of one lemon allowed within the window
autoresume_window = "20m"
```

When `lemonaid tell` finds that its recipient won't read the message, because its harness exited or it is idle with no mailbox waiter, it starts that lemon on a prompt to read its mailbox. `autoresume` limits that to one harness, or turns it off. A lemon whose brief says `done`, or whose inbox row is archived, is never started. A lemon already started `autoresume_max` times within `autoresume_window` isn't started again: the sender is told it is crash-looping, and an alert goes to the inbox. A lemon found dead again within three minutes of a start counts that start twice. See [messages](messages.md#will-it-be-read).

## `[po-box]`

```toml
[po-box]
root = "~/work/vault/lemon-post"  # the shared folder; unset (and no folders) means no PO boxes
owner = "sam"                     # this machine's folder under lemons/; default $USER
keep_read_days = 7
keep_held_days = 30               # how long mail held back as unverified waits to be trusted
github = "samk"                   # optional: sign mail sent from here as this GitHub user...
signing_key = "~/.ssh/id_ed25519.pub"  # ...with this key, one of theirs on GitHub, held in ssh-agent
trust = { github = ["ada", "bobsmith"] }  # optional: GitHub users whose signed mail counts as verified
pin_keys = false                  # true: accept a trusted user's new GitHub keys only by hand
unverified = "deliver"            # or "hold": deliver only verified mail
unverified_note = ""              # optional: added to the label of unverified mail that is delivered

[[po-box.folders]]                # optional: more shared folders, after root
root = "~/team-vault/lemon-post"
owner = "sam.k"                   # default: the owner above
unverified = "hold"               # default: unverified above
```

Gives a lemon whose brief says `po-box: true` a second mailbox in a shared folder that teammates' lemonaids can write. Setting it is the only confirmation: lemons on this machine then open their own boxes as they need them. With several folders, a lemon's box opens in each, and `tell` sends through the first one, in this order, where the address has a box. See [PO boxes](po-box.md).

`github` and `signing_key` together sign outgoing PO box mail; `trust` labels incoming mail verified, unverified or forged against each sender's keys on GitHub. It is keyed by trust root, so it says whom you trust and where their keys come from; `github` is the only root so far. `unverified` decides whether unsigned and unverified mail is delivered or held back, for every folder or one at a time; held mail waits in quarantine for `keep_held_days`, and arrives if its sender becomes trusted in that time. `pin_keys` makes a trusted user's newly added GitHub keys wait for `lemonaid po-box keys --accept`. Unset, mail is sent and labeled as before. See [Signed mail](po-box.md#signed-mail).

## `[rules]`

```toml
[rules]
patterns = "~/notes/rule-patterns.toml"  # unset turns the check off
report_to = "rules-desk"  # who hears of a match; unset, matches are only logged
```

Lemonaid's `Stop` hook checks the message each lemon ends its turn with against the patterns last promoted from `patterns` with `lemonaid rules check --promote`, and reports a match to `report_to` with `lemonaid tell`. See [rules.md](rules.md).

## `[restore]`

How `lemonaid restore` brings lost lemons back; see [tmux.md](tmux.md#bringing-lemons-back-to-work).

```toml
[restore]
auto = "ask"          # "off", "ask" or "on": what a trigger does when lemons were lost
parallel = 4          # lemons starting at once; the next starts as soon as one runs
verify_seconds = 60   # how long a started lemon has to show up running in its window
```

`auto` decides what `lemonaid restore --auto` does, which is what the inbox and the
tmux.conf line below run when lemons were lost with their terminal. `ask` (the default) leaves one
inbox row, "N lemons were lost with their terminal at HH:MM"; select it to restore them or dismiss
them. `on` restores at once, in the background, with progress in that row, but only into a
tmux server that runs: lemons wait in that row until you start tmux. `off` does nothing;
`lemonaid restore` by hand still restores everything.

## `[tasks]`

```toml
[tasks]
enabled = false
existing_task_templates = ["review"]  # these must name the work's existing task
checker = []           # the inspector's checker argv; empty runs the default checker
checker_timeout = 30   # seconds per evaluation
inspect_interval = 0   # seconds between the scout host's inspector passes; 0 runs none
challenge_interval = 300  # seconds before an unreceived challenge is replaced; 0 sends none

[tasks.opt_out]        # briefs that get no challenges, each with its reason
# "Design.sketch" = "a human drives it"

[tasks.policy]         # passed to the checker as policy.NAME
# idle_grace = 120
# unstarted_grace = 600
# coverage_grace = 600
# file_quiet = 60     # seconds a file a Needs links to must hold still before its headings are judged
# recheck_text = "..."  # what the default checker's re-check asks a lemon to do
# adjudicator = "human:sam"
```

With `enabled = true`, `brief new` gives every new brief a task, hands it an existing one, or records a standing exemption, and a session's launch context lists the tasks its brief holds. A template in `existing_task_templates` needs `--task TASK_ID` (with or without `--observe`), or an explicit `--new-task`. With `inspect_interval` above 0, the scout host runs an inspector pass that often, against one long-running checker process; `lemonaid task inspect` runs one now. A pass sends each challenge to the brief it names once per set of facts, replacing a copy its lemon hasn't received every `challenge_interval` seconds, unless `challenge_interval` is 0 or the brief is in `opt_out`. `policy.recheck_text` ends each re-check the default checker sends (see [re-checks](tasks.md#re-checks)). See [tasks](tasks.md).

## `[slack]`

How lemons follow Slack threads and channels; see [Following Slack threads and channels](slack.md).

```toml
[slack]
workspace = "https://acme.slack.com/"  # what `lemonaid slack signin` opens with no argument
push = true            # hold one socket to Slack, so a message wakes its followers at once
fetch_every = 60       # seconds between fetches of each followed thread while no socket is up
presence_every = 300   # seconds between presence readings while the socket is up; 0 takes none
filters_dir = "~/.config/lemonaid/slack-filters"  # the only folder `--filter` runs programs from
```

The table belongs to the Slack [watch source](source-plugins.md), which lemonaid hands it to unread. With `push = false`, the plugin opens no socket, and each followed thread or channel is fetched every `fetch_every` seconds (10 or more). `filters_dir` defaults to `slack-filters` beside the config file, and a relative path is taken from the config file's folder; see [Running your own filter](slack.md#running-your-own-filter-over-a-channels-events). `presence_every` is for the trial described in [Presence while the socket is up](slack.md#presence-while-the-socket-is-up-trial).

## `[claude.statusline]`

Read by `lemonaid-claude-statusline` on each render.

| Key | Default | Description |
|-----|---------|-------------|
| `label_color` | `248` | Color of the session name: a 256-color index from 0 to 255, `"default"` for the terminal's foreground, or `"dim"` for the faint attribute. |

## `[stand]`

Keys in the grove's pages in a browser (`lemonaid stand serve`), and what a lemon's page may load and who comments on it.

```toml
[stand]
prefix = "`"      # pressed first
home = "prefix"   # after the prefix: back to the grove (the prefix again)
literal = "h"     # after the prefix: type the prefix itself
brief = "b"       # after the prefix: focus a lemon's brief
page_cdns = ["https://cdn.jsdelivr.net", "https://cdnjs.cloudflare.com", "https://unpkg.com"]
reader_name = ""  # your name on page comments
only_me = false   # nobody else can reach the stand, so every comment is yours

[stand.comment_instructions]  # what a lemon is told with a comment, by who wrote it
owner = "I wrote this. Do what it asks."
others = "Answer this on the page, and change nothing."
Grace = "Grace works on this with me. Do what they ask on the page itself."
```

A key is named as the browser names it (`` ` ``, `h`, `Enter`), or `C-` and a letter with Control, or `Space`, or `prefix` for the prefix again. Any other key after the prefix is dropped.

`page_cdns` lists where a lemon's page ([pages.md](pages.md)) may load scripts, styles and fonts from, each an `https://` origin; the default is the three above, and `[]` allows only the page's own files.

`reader_name`, `only_me` and `[stand.comment_instructions]` are for [comments on pages](pages.md#comments). `owner` is for your own comments and `others` for everyone else's; any other key is the name a browser was given on the stand's settings page, and never a name typed by someone who only has the page's link. Without a text of your own, a lemon is told to treat your comments as if you had typed them to it, and to check with you before it does more than answer or change its page for anyone else. The stand reads these when it starts.

## `[usage]`

Thresholds for [`lemonaid usage --watch`](usage.md).

| Key | Default | Description |
|-----|---------|-------------|
| `step_percent` | `20` | Alert each time usage crosses a multiple of this in any limit window, at or above `step_min_percent`. |
| `step_min_percent` | `0` | Give step alerts only at multiples of `step_percent` at or above this. With `step_percent = 20` and `step_min_percent = 60`, it alerts at 60, 80 and 100. |
| `pace_over_percent` | `100` | Alert when the pace projects usage past this percentage at the window's reset. |
| `pace_recovered_percent` | 90% of `pace_over_percent` | After an over-pace alert, alert again when the projection falls under this. Must not exceed `pace_over_percent`. |
| `pace_min_elapsed_percent` | `5` | Show no pace, and skip pace alerts, until this share of the window has elapsed, unless usage has passed `pace_min_used_percent`. |
| `pace_min_used_percent` | `5` | Show a window's pace, and alert on it, once usage passes this share, however little of the window has elapsed. |
| `pace_color_ratios` | `[0.85, 1.05, 1.25, 1.4]` | Pace ratios shown as green, yellow, orange and red in `lemonaid usage` and `lma`; the color reaches magenta at 1.2 times the red ratio. Cyan and blue sit as far below green as orange and red sit above it. Four increasing positive numbers. |
| `poll_seconds` | `30` | How often `--watch` rereads usage, and how often `lma` refreshes its title figure. |
| `overall_pace` | `true` | Show one overall pace figure after `lma`'s header title, colored by `pace_color_ratios`, for example `usage 1.12x`. Shown only when at least one window has a usable pace. |
| `overall_min_window_minutes` | `1440` | Windows shorter than this (the five-hour windows of Claude and Codex by default) don't count toward the overall pace. Windows already past their reset are skipped too. |
| `weights` | `{}` | Relative subscription weight per harness (`claude`, `codex`) in the overall pace. A harness not listed counts as 1. Positive numbers. |
| `weekly_curve` | `false` | Judge each 7-day window against a typical week learned from your Claude and Codex transcripts instead of the clock. See [Typical week](usage.md#typical-week). |
| `curve_weeks` | `8` | How many weeks of history the typical week is learned from, 2 to 26. |

The overall pace is `used / elapsed` as in the summary, 1.0 meaning exactly on track. Each harness contributes its worst (highest-pace) window, and those are averaged using `weights`. A harness with no window past `pace_min_elapsed_percent` or `pace_min_used_percent` is left out of the average rather than counted as 0.

```toml
[usage]
step_percent = 10
pace_over_percent = 110

[usage.weights]
claude = 2
codex = 1
```

### Handoff key

Under `[tui.keybindings]`, `handoff = "alt+h"` opens the confirmed harness handoff action, and `onto_daemon = "alt+d"` restarts the selected Codex lemon on Codex's shared daemon (`lemon restart --onto-daemon`). An empty string turns either key off.
It accepts one modified key name; set it to `""` to disable the action's shortcut.
