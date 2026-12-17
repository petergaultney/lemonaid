# Recommended setup

This is the setup we suggest, one choice at a time. You don't have to read it: ask any lemon to **"check my lemonaid setup"**, and it goes through this page with you. Ask again after an upgrade, and it brings up only what is new or has gone missing.

`lemonaid for-lemons setup` prints this page for the version you have installed.

## Going through it with someone

You are the lemon, and they decide. Nothing here is required.

1. **See what they have.** Read `lemonaid config show`, `~/.tmux.conf`, `~/.claude/settings.json`, and `setup-choices.md` in the folder `lemonaid config path` names, if it exists. Then run the two checks under [Hooks and skills](#hooks-and-skills).
2. **Compare it with each change below.** An entry can hold several: each key is a change of its own. A change is settled if it is in place, if they have their own value for it, or if `setup-choices.md` says no. Never swap a value they chose for the one shown here.
3. **Say what is left,** in a few lines: changes they haven't been asked about, ones they said yes to that are now missing, and [old settings](#old-settings) they still use and haven't said no to changing. If nothing is left, say so and stop.
4. **Offer one entry at a time.** Say what they will see, show the exact lines and the file, and wait for a yes. They can take some of an entry's keys and not others. Offer everything under [For everyone](#for-everyone), but under [When it fits](#when-it-fits) only what suits how they work.
5. **Add the lines to what is there.** A TOML file can have each table only once, so put a key under the `[tui]` they already have. In a JSON file, add to the `env` they already have.
6. **Check the edit at once.** After changing lemonaid's config, run `lemonaid config show >/dev/null`. It prints nothing if the config is fine. If it prints a `Warning:`, undo the edit, because lemonaid may be ignoring their whole config until then.
7. **Write down each answer** in `setup-choices.md`, one line per change, so that the next lemon doesn't ask again. Name a config change by its table and key, and anything else by its heading here:

```markdown
- Status line: own, 2026-12-17, has a theme
- Lemon names in their own status line: yes, 2026-12-17
- [tui] brief_status: yes, 2026-12-17
- [tui] brief_names_in_inbox: no, 2026-12-17, likes the session names
- Old setting resume_window: no, 2026-12-17
```

Inbox settings show after `lemonaid tmux scratch --restart`, and tmux ones after `tmux source-file ~/.tmux.conf`.

## For everyone

### Hooks and skills

Hooks put each session in the inbox, and skills teach lemons to keep their briefs. An upgrade can change both, so having some already doesn't settle this. Check with these, which change nothing:

```sh
lemonaid hooks install --harness claude --dry-run   # a line starting "would" is work to do
lemonaid skills list                                # each one they have says "(installed)"
```

If they use Codex, check `--harness codex` too. With a yes, run the first without `--dry-run`, and run `lemonaid skills install`. After an upgrade, run the second even if every skill is installed, to get the new text. Both leave their own hooks and skills alone.

### Keys

One key opens the inbox from anywhere, and the mouse switches lemons. `lemonaid for-lemons tmux-keys` says how to add keys without taking one they use. Offer the inbox and brief keys first, with `set -g mouse on`.

### Status line

The line at the bottom of tmux shows the session's name and a colored tab for each window. In `~/.tmux.conf`:

```tmux
run-shell -b 'lemonaid tmux labels'
set -g status-interval 5
setw -g window-status-format " #I:#{?@lemonaid_label,#{@lemonaid_label},#{pane_current_command}} "
setw -g window-status-current-format " #I:#{?@lemonaid_label_current,#{@lemonaid_label_current},#{pane_current_command}} "
setw -g window-status-style none
setw -g window-status-current-style "bg=colour238,bold"
setw -g window-status-separator "│"
set -g status-left '#[bg=#5865F2,fg=#FFFFFF,bold] #{session_name} #[default]'
```

If they have a status line of their own, keep it, and write down `own`. Offer "Lemon names in their own status line" as a separate change: the `run-shell` line, and an edit to their tab format so that only a lemon's tab shows lemonaid's label, as [Lemon labels](tmux.md#lemon-labels) shows with `@lemonaid_lemon`.

### Lemon names on tabs

Without this, every Claude tab reads `claude`. With it, each shows which lemon it is, such as `🍋 SkullHen`. It needs the status line above, or the edit to their own, and the lemon needs a brief. In lemonaid's config:

```toml
[tmux-window]
lemon_label = "🍋 {name}"
```

`"🍋 {name} ({model_short})"` adds the model.

A tab names whatever has the keyboard, so it reads `lma` while they are in the inbox.

### What each lemon is doing

Inbox cards show each lemon's status in color, what it needs, and the same name as its tab:

```toml
[tui]
brief_status = true
brief_names_in_inbox = true
mid_turn_working = true
```

The last one shows a lemon as `active` while it works on your answer, not still `blocked`.

### The inbox stays beside you

The inbox follows from window to window, and keeps the width they drag it to. It needs tmux 3.6:

```toml
[tmux-session]
follow_scratch = true
autosave_scratch_size = true
```

`follow_scratch` counts only the first time the inbox opens on a tmux server. On one where it has already opened, `lemonaid tmux scratch --follow` turns following on, so run that too if they say yes.

### Lemons that wait longer

Lemons use Claude Code's background tasks to wait for long commands, and sometimes for messages. A task stops after 30 minutes unless the lemon asks for longer, and it can't ask for more than 2 hours. This raises that limit, and lemonaid's skills tell lemons to ask for the new one. In `~/.claude/settings.json`:

```json
{
  "env": {
    "BASH_MAX_TIMEOUT_MS": "2147483647"
  }
}
```

### Shared rules

[grove-practices](https://github.com/petergaultney/grove-practices) has written rules for lemons that work side by side, such as when to ask you something and how to say they are stuck. Start with `grove-basics`, then add `hq-and-leads` once HQ is handing out work. Someone with many rules of their own may also want `rules-ombudsman`, which fixes a rule that lemons keep breaking. Each one's README says how to turn it on. Show them the rules before you do, and agree on which lemons get them: `grove-basics` suits every lemon with a brief, and the others are mostly for HQ, leads or the ombudsman.

## When it fits

### Context use

For someone with long conversations: how full each lemon's context is, in the inbox and under Claude's prompt. It replaces Claude's status line, so ask if they have one. In `~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "lemonaid-claude-statusline"
  }
}
```

And in lemonaid's config, where 100% then means "time to start fresh":

```toml
[tui.context_threshold]
claude = "60%"
```

### Folding idle lemons

For someone with more lemons than fit on the screen. Lemons that are idle and need nothing fold into one line, which `w` opens:

```toml
[tui]
fold_statuses = ["idle"]
```

### Quiet turns

For someone whose lemons mark themselves unread with nothing to say. A final message that starts with `(quiet)` or `(fyi)` leaves the lemon read:

```toml
[inbox]
auto_read = ['^\(quiet\)', '^\(fyi\)']
```

Lemons have to be told to write it. [Shared rules](#shared-rules) does that, or a line in their `~/.claude/CLAUDE.md`.

### One click to look

For someone who picks lemons with the mouse. One click shows a lemon and leaves the keyboard in the list, a second moves to the lemon, and the list fades while it isn't selected. The first click does that only if [the inbox follows them](#the-inbox-stays-beside-you); otherwise it moves to the lemon at once.

```toml
[tui]
double_activate_focus = true
unfocused_dim = 40
```

### Tasks between lemons

For someone whose lemons hand work to each other, so that no piece of it is forgotten. Each piece has one lemon holding it, and lemonaid messages a lemon that goes idle when the next move is its own:

```toml
[tasks]
enabled = true
inspect_interval = 300
```

Without `inspect_interval`, work is tracked but no lemon is reminded on its own. A lemon that is waiting for something, such as a person or CI, is left alone. Tell them that each new brief then comes with a task unless it is told otherwise, and that a lemon can't say `done` while it holds work and has no live lemon above it to check that work. [Tasks](tasks.md) has the rest.

### Models to choose from

For someone who wants a cheaper model for small jobs. HQ can then pick one with `--preset`:

```toml
[launch.presets.claude-sonnet]
harness = "claude"
args = ["--model", "sonnet"]
description = "Routine fixes and coordination"
```

Keep what starts now when no preset is named. If they have a `default` or `shape` under `[launch]`, any preset, or `[tmux-session.templates]`, add only the lines above. If they have none of these, plain `claude` starts now, but only until the first preset exists, so add this with it:

```toml
[launch]
default = "claude"

[launch.presets.claude]
harness = "claude"
```

If they like an editor or a shell next to each lemon, add a [shape](config.md#independent-session-shapes-and-lemon-presets).

### A folder per task

For someone whose lemons work on one repo at the same time. Each piece of work gets its own folder and session from one command. The lines depend on how they make folders, such as git worktrees: see [places](places.md), and test them with `lemonaid place list`.

### Pull requests

For someone who uses GitHub's `gh`. Briefs show whether each PR is open, a draft or merged:

```toml
[brief]
pr_state = "gh pr view {ref} --json state,isDraft --jq 'if .isDraft then \"draft\" else (.state | ascii_downcase) end'"
pr_url = "gh pr view {ref} --json url --jq .url"
```

### Codex

For someone who also runs Codex: `lemonaid hooks install --harness codex`, then trust the hooks in Codex's `/hooks`. [Codex setup](codex.md#setup) has the rest. If its lemons write documents outside their own folder, list those folders in `codex_writable_roots` under `[tmux-session]`. That works for a Codex that lemonaid starts in the `workspace-write` sandbox. It replaces any `writable_roots` in Codex's own config, so copy over the ones they still want.

### Obsidian

For someone who keeps notes in Obsidian. Note paths in a brief open there:

```toml
[brief]
vaults = ["~/notes"]
```

### The grove

For someone with enough lemons to lose track of. The [grove](grove.md) is a map of them all, on one key: `lemonaid for-lemons tmux-keys` says how to add it. To have that key bring the inbox back as well:

```toml
[tmux-session]
grove_brings_follow_pane = true
```

## Old settings

These still work, but have a better replacement. Offer it, and say what changes.

| If they have | Offer |
|---|---|
| `waiting` or `working` in `fold_statuses` | `idle` or `active`, the same thing under its current name |
| `[tmux-session.templates]`, `resume_window`, `harness_window` | [Shapes and presets](config.md#independent-session-shapes-and-lemon-presets), which let any lemon use any layout |
| `#(lemonaid-tmux-window-status ...)` in `~/.tmux.conf` | The [status line](#status-line) above, which starts no program each time tmux draws it, and can show lemon names |

## Don't suggest these

These give lemons more freedom, so they are for the person to bring up. If they ask, explain what the setting allows first.

- `--allow-dangerously-skip-permissions` in a preset or `resume_command`
- `crossSessionInbound` in Claude's settings, which is only useful with that flag
- `claude_trust` on a places root
