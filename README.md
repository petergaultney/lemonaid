# 🍋🥤 lemonaid

Monitor progress of and switch between lemons (go on... say 'LLMs' three times fast)
running in the terminal.

<img width="900" alt="The lemonaid inbox as a left sidebar, a card per session, beside a Claude Code session" src="docs/images/inbox-left.png" />

## The grove

Press `Space` in `lma` and your lemons become a map. Each group is a block of ground, each terminal session a tree, and each lemon a dot hanging on its tree, colored by brief status. Nothing moves once it is placed, so you find a lemon by where it lives instead of scanning a list whose order changes with every status. A digit zooms into a block and a letter jumps to a tree's lemon (`2c`).

<img width="900" alt="The grove in its native window on macOS: four blocks of trees around a packhouse, each tree tagged with its session and a status color" src="docs/images/grove-window.png" />

In a terminal the same map is drawn in cells:

<img width="900" alt="The grove: four blocks of trees around a packhouse, each tree tagged with its session and a status color" src="docs/images/grove-overview.png" />

Zoomed into a block, each tree lists its lemons with their Brief-ID, status, model and context use:

<img width="900" alt="One block of the grove zoomed in, each tree beside a card for its lemons" src="docs/images/grove-block.png" />

The grove is in beta. Keys, gardening and the command line are in [docs/grove.md](docs/grove.md). On macOS it can also open in the native window above, which a key summons over your terminal ([the grove window](docs/grove.md#the-grove-window-beta-macos)).

## An inbox that stays in view

The inbox can live in a pane that follows you across every window and session
switch, so it is ambient rather than something you summon:

```bash
lemonaid tmux scratch --follow          # left or top, from config
lemonaid tmux scratch --flip            # move it to the other edge
```

On the left, above, each session is a card: name, then time, cwd and branch,
then the message wrapped over as many lines as the pane can spare. With
[`brief_status`](docs/config.md#tui) on, a card also shows its lemon's brief:
a red headline and what it needs from you when `alert`, yellow when `blocked`,
green when `merge`, purple when `approve`, brown when `review`, blue when `done`,
teal while `running`. A brief that sets no status shows its lemon's own state:
`active` mid-turn, dimmed while `idle`, and red `deaf` or `dead` when a message to
it would not be read ([brief status](docs/brief-status.md)).

Across the top, it has room for columns instead, one row per session, with
`alert` rows red, `blocked` rows amber, `merge` rows green, `approve` rows purple,
`review` rows brown, `done` rows blue, and `running` rows teal:

<img width="900" alt="The inbox as a top strip, one row per session, above a Claude Code session" src="docs/images/inbox-top.png" />

The inbox's title turns teal while it has keyboard focus, and in the top strip
the column header turns the unread marker's colour while something is waiting
for you. `prefix+l` toggles focus between the inbox and your work; `q` parks it
until you want it back.

To see it with invented sessions before wiring up your own:

```bash
uv run scripts/demo-inbox.py            # a throwaway tmux server, own inbox
uv run scripts/demo-inbox.py --kill
```

The screenshots here come from that demo:
`uv run scripts/demo-inbox.py --no-attach` (add `--top` for the strip), then
`uv run scripts/demo-screenshot.py docs/images/inbox-left.png`.

The grove screenshots come from `uv run scripts/demo-grove.py` and then
`uv run scripts/demo-screenshot.py docs/images/grove-overview.png --columns 232 --rows 62`;
for the zoomed block, `uv run scripts/demo-grove.py --keys 3 --columns 180 --rows 46` and the same
command with `grove-block.png`, `--columns 180 --rows 46`.

The grove window screenshot comes from `uv run --extra web scripts/demo-grove-window.py docs/images/grove-window.png`
(macOS), which stages the same grove and has the window write out its own picture, so no
other part of your screen is captured. The brief image in `docs/places.md` is
`uv run scripts/demo-inbox.py --no-attach --width 50 --brief` rendered at `--columns 140 --rows 38`.

Full setup, keybindings, and behaviour: [docs/tmux.md](docs/tmux.md).

## How It Works

Lemonaid has two parts: **hooks** that fire when your lemons need attention, and a **TUI** (`lma`) that shows what's going on and lets you jump to sessions.

1. You add hooks to Claude Code, Codex CLI, and/or OpenCode (see [Integrations](#-integrations) below)
2. When a session stops or needs input, the hook writes a notification to a local SQLite database
3. The `lma` TUI displays active notifications, watches transcripts for live activity, and auto-archives sessions when they end
4. When you select an active session, you are taken directly to that pane/tab in `tmux`, WezTerm or cmux
5. Over time, archived sessions accumulate into a searchable **session history** — press `h` to browse past sessions across all projects and resume them

The TUI doesn't need to be running for notifications to arrive (hooks write directly to the DB), but it does need to run for live activity updates and automatic archiving.

## Features

- **[Who did what](docs/audit.md)**: `lemonaid audit` lists who archived, revived or edited another lemon's brief, restarted a lemon, archived inbox cards, or opened and tossed places, and why. The actor is worked out automatically: a lemon's Brief-ID from its harness environment or tmux pane, your login at a terminal, or a lemonaid job such as the idle sweep.

- **[Restart a lemon](docs/lemon-restart.md)**: `lemonaid lemon restart <lemon>` resumes one live Claude or dedicated Codex conversation in its own tmux pane after an exact-PID stop, with `--dry-run` and saved operation status.
- **[End a lemon](docs/lemon-end.md)**: `lemonaid lemon end <lemon>` ends one lemon, such as a reviewer whose PR merged, without tossing the place it shares: it stops its harness and waiters, closes its own pane, and archives its brief. It checks only that the brief's Status is one you expect (`done` by default). A merged or closed PR's event names each lemon its watcher may now end.
- **[Move a lemon](docs/lemon-move.md)**: `lemonaid lemon move <lemon> <place>` resumes one live Claude or dedicated Codex conversation in another place's directory and workspace, keeping its Lemon-ID and brief, and closes the pane it left.

- **[Jump from a link](docs/go.md)**: `lemonaid go <Lemon-ID | channel>` switches to a lemon's tmux pane or cmux surface, and `--link` prints a clickable link. macOS URL-handler setup is documented.

- **[PR numbers in the inbox](docs/places.md#pr-numbers-in-the-inbox)**: A session shows its PR numbers beside its name, from its brief or an optional per-root branch lookup hook. When a URL is available, modifier-click opens the PR.

- **[Context use in the inbox](docs/config.md#tuicontext_threshold)**: Opt in to see how much context each Claude and Codex lemon has used, as a percentage of a threshold you set per backend or model, coloured from blue to red at the threshold

- **[Stall check](docs/config.md#inbox)**: A card says "stuck 45m: reviewer's move on #238" when the lemon that owes the next move on a PR has sat idle past `stall_minutes`; `lemon doctor --stalls` lists the same.

- **[Subscription usage](docs/usage.md)**: `lemonaid usage` shows how much of each Claude and Codex limit window is used against its pace, and `--watch` blocks until usage crosses a step or is on track to run out before the reset. Thresholds are configurable.

- **[Vault paths in the terminal](docs/vault-links.md)**: `lemonaid terminal vault-links iterm2` (or `wezterm`) installs a rule that opens a printed `.md` path under a `[brief] vaults` root in Obsidian when clicked, spaces in folder names included
- **Notification inbox**: Track which [Claude Code](docs/claude.md), [Codex CLI](docs/codex.md), [OpenClaw](docs/openclaw.md), and [OpenCode](docs/opencode.md) sessions need your attention, and what they're doing as they do it
- **Project names within a root**: An optional [per-root hook](docs/config.md#project-names-within-a-root) maps working directories to project labels in the inbox
- **Quiet sessions**: `H` hides or unhides the selected lemon through its brief, and `/` search includes hidden lemons. A lemon whose brief says `Hidden: yes` (`lemonaid brief hide`), such as a reviewer, stays out of the default inbox until you switch to them, select or pin them, or their brief enters a specially ranked status
- **Terminal integration**: Hit enter to jump directly to the waiting session's pane (supports [`tmux`](docs/tmux.md), [WezTerm](docs/wezterm.md) and [cmux](docs/cmux.md)). If the session has since died, it is resumed in a new pane in the same directory rather than the jump failing
- **Session history & resume**: Browse archived sessions across all projects, filter by name/cwd/branch, and resume directly or copy the command
- **Integrated search**: Press `/` to filter inbox and archive sessions as you type, including attached brief names; inbox rows keep their formatting and fill the list first, with archive matches below a divider when room remains
- **[Places](docs/places.md)**: Spin up a directory and its session in one command, and retire a single-purpose tmux workspace with optional directory cleanup in one command, while refusing hybrid workspaces. What "spin up a directory" means is a shell command you configure per repo, so worktrees (or whatever else you use) stay out of lemonaid's model
- **Briefs**: `b` on a session shows its brief name, `Brief-ID`, parent, `Status:`, what it needs from you, and the rest of `## Now` beside the lemon or in a tmux popup, without switching to it, with the live state of any PR the brief names when `[brief] pr_state` is configured. The name (`SkullHen` in `SkullHen.billing-retries`) is bold in brief IDs and children; `[tui] brief_names_in_inbox = true` also shows it after the session name in the inbox. `lemonaid brief show` prints the same from anywhere, including a worker's `## Executive Summary of Results`. A brief keeps its metadata (Brief-ID, status, parent, who asked for it, who edited it) in YAML frontmatter; older header-line briefs convert on their first edit. Questions a brief explains under `## Questions` show under what the lemon needs, and `a` answers one or `D` asks for more detail, sent to the lemon's mailbox
- **[Edit a brief by hand](docs/keybindings.md#default-keybindings)**: `e` in `lma`, or `lemonaid brief edit <lemon>`, opens a lemon's brief in your editor, from the inbox or from the brief you are reading. You edit a copy; when you quit, it is merged with what the lemon wrote to the brief meanwhile, and the lemon is told what you changed
- **Harness handoff**: Press `Alt+h` in the inbox to choose a destination and confirm, or select a source with `--source LemonAce` (full IDs also work). Manually select Recovery in the inbox or pass `--recover --yes` to use saved context without an outgoing turn and replace the verified outgoing process in its existing pane. No second live lemon or extra window is kept. Lemonaid does not detect exhausted credits or choose recovery automatically. Move an attached brief from Claude to Codex, or back, with `lemonaid brief handoff --to <harness>`. A handoff to the lemon's own harness gives it a fresh session in the same pane, and so does `/clear` in a Claude lemon. In tmux, the target replaces the old harness in the same pane after readiness; a failed cutover resumes the old session there. After Ctrl-Z returns control to an interactive shell, run the same command there; Lemonaid finds the stopped harness on the controlling TTY, waits for its handoff brief, and starts the replacement in that terminal. It refuses to guess when TTY matches are ambiguous. Without a live tmux pane, pass `--brief FILE` to select an attached source explicitly and use the manually staged status/start-command flow. The old session stays available by its original ID.
- **[Lemon messages](docs/messages.md)**: Each brief carries a stable ID for its file mailbox. Send Markdown by ID, channel, or brief name with `lemonaid tell`; receive one with `lemonaid mailbox next --self` or wait with `lemonaid mailbox watch --self`. Codex lemons get messages queued into their threads by a self-starting delivery service; an optional Stop hook keeps each Claude lemon's waiter armed. `tell --wake` brings back a lemon that finished to read its message, and `lemon archived` lists the ones it could
- **[PO boxes](docs/po-box.md)**: A lemon whose brief says `po-box: true` gets a second mailbox in a shared folder (an Obsidian Relay shared folder works), so teammates' lemons can reach it with `lemonaid tell <owner>/<lemon>`. Its watcher opens, renews and closes the box; the mail arrives with the local mail, labeled as unverified and from afar
- **[Rule checks](docs/rules.md)**: Name a file of regexes in `[rules]`, and lemonaid's Stop hook checks the message each Claude or Codex lemon ends its turn with against them. Each match is logged and reported to a lemon you choose, and a pattern that has proved itself can hold the stop once to tell the lemon the rule. `lemonaid rules replay` tries patterns on past turns first
- **Starting lemons from config**: `lemonaid lemon start` runs a preset's lemon command beside you (a new tmux window or WezTerm tab) or in `SESSION:WINDOW`, with a brief, parent, and name, and never over a live process. Codex starts past its trust and update prompts.
- **Child briefs from templates**: `lemonaid brief new --child` writes a brief for a lemon not started yet, with its parent filled in, ready for `place open --brief` or `lemon start --brief`. `--template review` writes a PR reviewer's brief with its waiters; your own templates go in `~/.lemons/brief-templates/`
- **[Starting your HQ](docs/hq.md)**: A guide to setting up a pinned lemon that watches your other lemons: hooks, adopting running lemons, its waiters, recovering after a restart, and a starter prompt
- **[Parent links](docs/lineage.md)**: Record which lemon handed another its work, by Lemon-ID, with `place open --parent self` or `lemonaid lemon parent`. `lemon children` lists a parent's children with their brief status, and `tell --parent` and `tell --child` message along the links
- **[The grove](docs/grove.md)** (beta): `Space` in `lma` opens a map of your lemons where each group is a block and each session a tree, and nothing moves once placed. A digit zooms into a block, a letter jumps to a tree's lemon (`2c`), and `/` finds one by Brief-ID. `Tab` enters select mode, where the same keys choose a lemon and show its card instead of jumping, and single letters edit it. `lemonaid key 5e` tells a lemon which lemons a key you typed in the grove or inbox reaches. `lemonaid grove show --json` lets a lemon read the layout, and `grove plant` with `show --json`'s warnings let it garden a block, in a proposed layout it applies once you agree
- **[Groups](docs/groups.md)**: Name a set of lemons with `lemonaid group`, a lemon and its descendants at once with `--tree`, or a new child with `place open --group`. A lemon can be in several groups, and each member brief carries a `Groups:` line so its groups follow it to another machine. `lma` draws groups in a persistent manual order with headers filled in each group's color and a padded, status-colored symbol badge and count per represented brief status, and edits groups in place: `Shift`+`↑`/`↓` moves a group, `G` groups a lemon with its descendants, `+` and `-` add and remove, and `C` saves a group's color
- **[One watcher per lemon](docs/watch.md#a-briefs-subscriptions)**: `lemonaid watch --self` reads the brief and gathers its subscriptions, PRs, docs, children and mailbox messages into one wake. One scout host process delivers each lemon's batches into its session: through the session socket for Claude, and with `codex queue` for Codex.
- **[Watches](docs/watch.md)**: `lemonaid watch doc`, `watch pr`, `watch reviews`, `watch mentions`, `watch notifications`, `watch file`, and `watch briefs --children` wait, at no token cost, for a comment on a document (Relay Comments, or any format a [document plugin](docs/doc-plugins.md) reads), activity on a GitHub PR, a request for your review, an @mention of you on a PR no lemon watches, a changed file, or a child entering `merge`, `done`, or statuses selected with `--to`, then wake the lemon: a Claude background task exits or a Codex thread gets a queued message. OpenClaw sessions get an agent turn for document comments. Missing watched documents and paths can suggest nearby replacements for the lemon to confirm; subscriptions stay unchanged. Watches automatically record restartable commands in an attached brief. A lemon's own edits to a document it watches, by any tool, and its own pushes don't wake it (`lemonaid hooks install`, for Claude Code and Codex). PR comment watches include outdated and resolved threads by default, with optional filters for quieter waits. Under `watch --self`, each PR wakes a lemon only for the events its role (author, reviewer or parent) needs, any other PR its brief links to wakes it once, on merge or close, to ask whether the link still matters, and a GitHub outage is reported once, after a debounce. Add `watch pr --ci` to wake when CI finishes, passing or failing. `lemonaid watch stop --self` stops the caller's own waiters, one or all, and only those. `lemonaid watch restart <Lemon-ID>` restarts every waiter one lemon has, the ones it started by hand included, without that lemon doing anything.
- **[Review comments in your files (pith)](docs/pith.md)**: Comment on code and notes where they are, in Python and Markdown files, from nvim or the command line, in threads a lemon answers in place. `pith` ships beside lemonaid as a document plugin, so a lemon's doc waiter wakes for your comments and its replies show under it in the inbox until you read them
- **[Slack threads and channels](docs/slack.md)** (macOS): A lemon lists `lemonaid watch slack <link>` under its brief's `## Watching` and is woken with each new message, optionally only those matching a regex, read with your own Slack session after `lemonaid slack signin`. One socket serves every lemon, and lemonaid only reads Slack
- **[Command exits](docs/watch.md#watching-commands)**: `lemonaid run --self -- <command>` runs a long command in any terminal, `nohup` or tmux window and wakes the lemon with its exit status when it ends; `watch command --wait <pid>` does the same for a process already running, without the status
- **[Event notes](docs/event-notes.md)**: Add your own instructions to one kind of watcher event, such as a child going `done`, with a file in `~/.lemons/event-notes/`. Lemonaid appends it to every event of that kind it delivers
- **[GitHub notifications](docs/github-notifications.md)**: `lemonaid github notifications list|show|read` lists your unread GitHub notifications with what triage needs, including whether you already acted on each, and marks them read; `watch notifications` wakes a lemon with new ones in batches, and the `triage-notifications` skill keeps them triaged in a doc you approve by checkbox
- **[Skills](docs/skills.md)**: `lemonaid skills install` installs `brief`, `watch-doc`, `watch-pr`, `watch-briefs`, and `triage-notifications` skills for Claude Code and Codex, with your own additions appended from `~/.lemons/skills/<name>/overlay.md`, and skills from other tools, directories or repos named under `[[skills.sources]]`
- **[Brief status cards](docs/config.md#tui)**: Opt in with `[tui] brief_status = true` to color cards by attached brief status, show what a lemon needs from you or is waiting on, and how long it has held its status
- **[Brief edit verbs](docs/for-lemons.md#briefs)**: `brief section` edits any heading, `brief bullet` changes a bullet anywhere, and `brief pr` and `brief doc` maintain watched tables. `brief migrate` promotes legacy Next, PRs, Docs and Done headings out of Now, and `brief waiter` edits `## Watching`; `brief check` finds what a hand edit broke, and the Claude Stop hook runs it
- **[Auto-read](docs/config.md#inbox)**: Regexes in `[inbox] auto_read` leave a session read when its turn ends with a matching final message, so routine turns don't ask for attention
- **[Arrangers](docs/arrange.md)**: `[inbox] arrange` names a program, in any language, that reorders `lma`'s list and chooses what folds. `lma` keeps it running and falls back to its own order when it fails, and `lemonaid inbox arrange check` tries one against your inbox
- **[Restore](docs/tmux.md#surviving-a-crash)** (`tmux`): `lemonaid restore` rebuilds the tmux sessions your lemons were in after a crash or restart, starts the most recently active lemons first (or the one you select), gives each its subscriptions back the moment it runs, and reports which ones came back working
- **[Notes](docs/config.md#notes-under-the-sessions)**: Keep a Markdown file of your own in view under the sessions in the sidebar, such as tmux key hints while you learn them. `N` hides it
- **Pins**: Hold a session at the top of the list, in an order you choose
- **Snooze**: Hold a session that needs attention "but not yet" until a time you pick, with a snoozed list so nothing goes missing. A lemon can snooze itself with `lemonaid inbox snooze --self`
- **Undo**: Reverse an accidental archive, mark-read, snooze, or rename - multi-level, with a toast naming what changed
- **Bootstrap**: `lemonaid claude bootstrap` imports historical Claude sessions from before lemonaid was installed into the archive
- **[Scratch pane size autosave](docs/tmux.md#saving-the-pane-size)**: Opt in to save settled border and keyboard resizes in follow mode; `Ctrl`+`s` remains available to save explicitly
- **Always-visible sidebar** (`tmux`): [Follow mode](docs/tmux.md#follow-mode) keeps the inbox in view across every window and session switch, on the left or across the top. Sessions render as cards when the pane is too narrow for columns. Without follow mode it is still a scratch pane you toggle with a keybinding, with no startup delay
- **Brief beside the lemon** (`tmux`): When the scratch pane follows on the left, `b` replaces the inbox with the selected lemon's brief and keeps keyboard focus there. `prefix+b` opens the brief from the lemon and focuses the scratch pane. The brief stays open as you switch lemons, by the grove or otherwise, and shows each one you land on, under a line counting every lemon by status whose badge pulses when a lemon's brief enters that status
- **Auto-refresh TUI**: See new notifications appear without losing your place

### Assorted helpers
- **Claude statusline**: Colorful statusline showing time, elapsed, git branch, context %, vim mode
- **[Lemon presets and session shapes](docs/config.md#independent-session-shapes-and-lemon-presets)**: Choose a window layout independently of a lemon's harness and model, append startup flags, and inspect the resolved launch before starting it
- **`tmux` session shapes**: Spin up new named workspaces with a predefined window layout; `tmux new` still reads the older templates
- **`tmux` window status formatting**: An optional `tmux` integration to keep your status bar sane

## Installation

```bash
uv tool install lemonaid-inbox
```

The package on PyPI is `lemonaid-inbox`, because `lemonaid` there is an
unrelated project. The commands are still `lemonaid` and `lma`.

After installing or upgrading, install lemonaid's skills for Claude Code and Codex:

```bash
lemonaid skills install
```

`lma` also refreshes skills you've installed when it starts after an upgrade, but a fresh
install needs the command once. See [Skills](docs/skills.md).

In tmux, add the [keys that work from any pane](docs/tmux.md#keys-that-work-from-any-pane), such as the grove or the inbox on `prefix` and a letter. A lemon can set them up with you.

To run from a checkout instead:

```bash
git clone https://github.com/petergaultney/lemonaid.git
cd lemonaid

# Install globally with uv, then install the skills
uv tool install --editable .
lemonaid skills install

# For development
uv sync
uv run pre-commit install
```

An install made before the rename is a uv tool named
`lemonaid`, which holds the same commands. Remove it once with
`uv tool uninstall lemonaid` before either install above.

On macOS, check the [tmux server setup](docs/tmux.md#tmux-server-setup) before
using follow mode, especially the file-descriptor limit and window options.

Before running or extending the test suite, read [docs/testing.md](docs/testing.md),
especially its watcher-isolation safety invariant.
For this repo's multi-lemon merge and live-install workflow, see
[docs/development.md](docs/development.md).

## 🍋 Integrations

### Claude Code

Add hooks to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "lemonaid claude submit" }] }],
    "Stop": [{ "hooks": [{ "type": "command", "command": "lemonaid claude notify" }] }],
    "PermissionRequest": [{ "matcher": "AskUserQuestion", "hooks": [{ "type": "command", "command": "lemonaid claude notify" }] }],
    "Notification": [{ "matcher": "permission_prompt", "hooks": [{ "type": "command", "command": "lemonaid claude notify" }] }]
  }
}
```

Features: sessions appear in the inbox the moment a prompt is submitted (`UserPromptSubmit`), questions asked mid-turn with `AskUserQuestion` notify you (`PermissionRequest`), auto-dismiss via transcript watching, live activity updates, binary patch for faster notifications.

**Full documentation**: [docs/claude.md](docs/claude.md) | [Binary patch](docs/claude-patch.md)

### Codex CLI

Add to `~/.codex/config.toml` **at the very top** (before any `[table]` headers):

```toml
notify = ["lemonaid", "codex", "notify"]
```

Features: auto-dismiss via session watching, live activity updates.

**Full documentation**: [docs/codex.md](docs/codex.md)

### OpenClaw

Register from within an OpenClaw TUI session:

```
!lemonaid openclaw register
```

Features: turn-complete detection, live activity updates, auto-dismiss on user input.

**Full documentation**: [docs/openclaw.md](docs/openclaw.md)

### OpenCode

Add this plugin at `~/.config/opencode/plugins/lemonaid.js` (or `.opencode/plugins/lemonaid.js` in a project):

```javascript
export const LemonaidPlugin = async ({ $ }) => ({
  event: async ({ event }) => {
    if (event.type === "session.idle" || event.type === "permission.asked") {
      await $`lemonaid opencode notify ${JSON.stringify(event)}`
    }
  },
})
```

Features: idle/permission notifications via plugin hooks, auto-dismiss via session DB watching, live activity updates.

**Full documentation**: [docs/opencode.md](docs/opencode.md)

## Terminal Setup

- **`tmux`** (3.0 or later; follow mode needs 3.6): See [docs/tmux.md](docs/tmux.md) for pane switching, back navigation, session shapes, and window colors
- **WezTerm**: See [docs/wezterm.md](docs/wezterm.md) for workspace/pane switching setup
- **cmux**: Switching to a session's workspace and surface, and resuming a dead one, needs no cmux configuration; see [docs/cmux.md](docs/cmux.md#setup) for the hooks and for running `lma` in the Dock

## Usage

```bash
# Open the inbox TUI
lma

# Or via the full CLI
lemonaid inbox

# List notifications (non-interactive)
lemonaid inbox list

# Print the list as lma draws it: order, groups, status and the fold
lemonaid inbox show
```

### Session order

The inbox and the scratch sidebar list sessions in the same order:

1. Pinned sessions, in the order you put them.
2. Sessions whose attached brief says `alert`: your move, and harm grows while it waits.
3. Sessions whose brief says `blocked`: a decision, answer, or review for you.
4. Sessions whose brief says `running`: a lemon minding a pipeline or other long process.
5. Sessions whose brief says `merge`: only your merge is left.
6. Sessions whose brief says `approve`: a reviewer recommends approving a teammate's PR, and only your approval is left.
7. Sessions whose brief says `review`: a teammate's approving review comes before your merge.
8. Sessions whose brief says `done`.
9. Every other unread session.
10. Every other read session: a brief without a status, or no brief.

With [`[tui] mid_turn_working`](docs/config.md#tui) on, a read session that is
mid-turn is drawn as `active` until the turn ends, whatever its brief says, unless
it says `running`. It keeps the place its brief gives it.

With [`[tui] fold_statuses`](docs/config.md#folding-sessions-by-brief-status) set,
read sessions of those statuses fold into one line at the bottom, which `w` opens.

Within each group other than the pins, unread comes first, then newest first.

### TUI Keybindings

| Key | Action |
|-----|--------|
| `Enter` | Switch to the session's pane |
| `1`-`9`, `0` | Switch to that row |
| `u` | Jump to the oldest unread session |
| `M` / `Alt`+`m` | Mark as read / unread |
| `A` | Archive |
| `s` / `S` | Snooze / list snoozed |
| `P` | Pin below the other pins, or unpin; `Shift`+`↑`/`↓` moves a pin |
| `b` | Show the session's brief |
| `Z` | Undo the last inbox change |
| `h` | Session history (`Enter` resumes, `c` copies the resume command) |
| `/` | Search inbox and archived sessions |
| `F` | Move the scratch pane between top and left |
| `?` | Show the key reference |
| `q` / `Escape` | Quit |

The full list, including rename, history filtering, and the brief view's own keys, is in [docs/keybindings.md](docs/keybindings.md), along with how to rebind them.

### Programmatic Access

For JSON output and programmatic access (useful for lemons), see [docs/for-lemons.md](docs/for-lemons.md)
— or run `lemonaid for-lemons`, which prints the same guide from any install.

## Configuration

Config file: `~/.config/lemonaid/config.toml` — see [docs/config.md](docs/config.md) for the full reference.

- [docs/keybindings.md](docs/keybindings.md) - Customize TUI keybindings
- [docs/tmux.md](docs/tmux.md) - tmux integration and session shapes
- [docs/wezterm.md](docs/wezterm.md) - WezTerm integration
- [docs/vault-links.md](docs/vault-links.md) - Clickable vault paths in iTerm2 and WezTerm
- [docs/cmux.md](docs/cmux.md) - cmux integration

## Architecture

- **inbox**: SQLite-backed session status storage with [Textual](https://textual.textualize.io/) TUI
- **claude**: Claude Code hook integration with transcript watching
- **codex**: Codex CLI hook integration with session watching
- **openclaw**: OpenClaw integration with turn-complete detection
- **opencode**: OpenCode integration with plugin events and live activity watching
- **brief** and **messages**: attached briefs, their popup and sidebar views, and the per-lemon file mailboxes behind `lemonaid tell`
- **places**: per-repo hooks that create and remove directories, and the tmux sessions opened in them
- **tmux** / **wezterm**: pane switching, the scratch pane and follow mode, session shapes
- **cmux**: switching to a session's workspace and surface
