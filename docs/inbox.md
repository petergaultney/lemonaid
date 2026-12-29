# The inbox

`lma` (or `lemonaid inbox`) lists your lemons' sessions, puts the ones that need you first, and switches your terminal to the one you pick.

This page covers how it gets its information, the order it lists sessions in, and what it can do. Every key is in [keybindings](keybindings.md), and every option is in the [configuration reference](config.md).

## How it works

The inbox is fed by **hooks** in each harness that fire when a lemon needs attention. `lma` is a terminal interface that shows what they report and jumps you to the session.

1. You add hooks to Claude Code, Codex CLI, OpenCode and/or OpenClaw (see [Integrations](../README.md#-integrations))
2. When a session stops or needs input, the hook writes a notification to a local SQLite database
3. `lma` displays active notifications; the session watcher watches transcripts for live activity and auto-archives sessions when they end
4. When you select an active session, you are taken directly to that pane/tab in `tmux`, WezTerm or cmux
5. Over time, archived sessions accumulate into a searchable **session history** — press `h` to browse past sessions across all projects and resume them

Hooks write notifications straight to the database, so none of the views needs to run for them to arrive. The session watcher, which records live activity and archives sessions that end, runs as a service of the scout host (`lemonaid watch host`), one per lemonaid home. Every view that shows lemons (`lma`, the grove, the stand, `grove show`) starts the host if none runs, and once its watcher runs the host stays up.

## An inbox that stays in view

The inbox can live in a pane that follows you across every window and session
switch, so it is ambient rather than something you summon:

```bash
lemonaid tmux scratch --follow          # left or top, from config
lemonaid tmux scratch --flip            # move it to the other edge
```

<img width="900" alt="The lemonaid inbox as a left sidebar, a card per session, beside a Claude Code session" src="images/inbox-left.png" />

On the left, each session is a card. It shows the session's name, then the time, working directory and branch, then its latest message, wrapped over as many lines as the pane can spare.

Across the top, there is room for columns instead, one row per session.

<img width="900" alt="The inbox as a top strip, one row per session, above a Claude Code session" src="images/inbox-top.png" />

With [`brief_status`](config.md#tui) on, a card or row is coloured by its lemon's brief status. A card also shows a headline and what the lemon needs from you.

| Status | Card | Row |
|---|---|---|
| `alert` | red | red |
| `blocked` | yellow | amber |
| `merge` | green | green |
| `approve` | purple | purple |
| `outside` | brown | brown |
| `done` | blue | blue |
| `running` | teal | teal |

A brief with no status shows its lemon's own state instead ([brief status](brief-status.md)):

- `active` while the lemon is mid-turn
- dimmed while it is `idle`
- red `deaf` or `dead` when a message to it would not be read

A grove given a name or color ([naming the grove](grove.md#naming-the-grove)) has
its name, in that color, before the inbox's title. The inbox's title turns teal while it has keyboard focus, and in the top strip
the column header turns the unread marker's colour while something is waiting
for you. `prefix+l` toggles focus between the inbox and your work; `q` parks it
until you want it back.

To see it with invented sessions before wiring up your own:

```bash
uv run scripts/demo-inbox.py            # a throwaway tmux server, own inbox
uv run scripts/demo-inbox.py --kill
```

Full setup, keybindings, and behaviour: [tmux](tmux.md).

## Session order

The inbox and the scratch sidebar list sessions in the same order:

1. Pinned sessions, in the order you put them.
2. Sessions whose attached brief says `alert`: your move, and harm grows while it waits.
3. Sessions whose brief says `blocked`: a decision, answer, or review for you.
4. Sessions whose brief says `running`: a lemon minding a pipeline or other long process.
5. Sessions whose brief says `merge`: only your merge is left.
6. Sessions whose brief says `approve`: a reviewer recommends approving a teammate's PR, and only your approval is left.
7. Sessions whose brief says `outside`: someone outside the grove comes before your merge.
8. Sessions whose brief says `done`.
9. Every other unread session.
10. Every other read session: a brief without a status, or no brief.

With [`[tui] mid_turn_working`](config.md#tui) on, a read session that is
mid-turn is drawn as `active` until the turn ends, whatever its brief says, unless
it says `running`. It keeps the place its brief gives it.

With [`[tui] fold_statuses`](config.md#folding-sessions-by-brief-status) set,
read sessions of those statuses fold into one line at the bottom, which `w` opens.

Within each group other than the pins, unread comes first, then newest first.

## Using it from the command line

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

## Finding a session

`Enter` switches your terminal to the selected session's pane, in [tmux](tmux.md), [WezTerm](wezterm.md) or [cmux](cmux.md). If the session has died since, lemonaid resumes it in a new pane in the same directory instead.

`/` searches as you type, across the inbox and archived sessions, and matches brief names too. Inbox rows come first, drawn as usual; archived matches follow below a divider when there is room. Lemons on other machines' groves you have [connected](grove.md#lemons-on-other-groves) are listed between the two. Those you [pull in or follow](grove.md#pulling-in-lemons-from-other-groves) are listed in their group, or below the inbox's own lemons when in none.

`h` opens your session history, every archived session across all projects. You can filter it by name, directory or branch, and `Enter` resumes a session or `c` copies its resume command.

`lemonaid claude import` adds the Claude sessions you ran before installing lemonaid.

[`lemonaid go`](go.md) switches to a lemon from outside the inbox, by Lemon-ID or channel, and `--link` prints a link that does the same when clicked.

## What a row shows

Each row says what its lemon is doing while it works, read from the harness as it goes. The list refreshes in place, so the cursor stays where you left it.

A row can also show:

- the PR numbers the lemon works on, from its brief or from a [per-root branch lookup hook](places.md#pr-numbers-in-the-inbox). Modifier-click opens the PR when its URL is known.
- a project label for its directory, from a [per-root hook](config.md#project-names-within-a-root).
- how much context a Claude or Codex lemon has used, as a share of a [threshold](config.md#tuicontext_threshold) you set per backend or model. It is coloured from blue up to red at the threshold.
- a stall, such as "stuck 45m: reviewer's move on #238", when the lemon that owes the next move on a PR has sat idle past [`stall_minutes`](config.md#inbox). `lemonaid lemon doctor --stalls` lists the same stalls.

## Keeping the list quiet

- **Pins** hold a session at the top, in the order you choose.
- **Snooze** hides a session that needs you, but not yet, until a time you pick. The snoozed list keeps it findable, and a lemon can snooze itself with `lemonaid inbox snooze --self`.
- **[Auto-read](config.md#inbox)** leaves a session read when its turn ends with a final message matching one of your `[inbox] auto_read` regexes, so routine turns don't ask for you.
- **Hidden lemons** stay out of the default list. `H` hides or unhides the selected lemon, and `lemonaid brief hide` does the same from the command line, as a reviewer's brief does when it starts.
  - A hidden lemon shows again when you switch to it, select or pin it, or its brief enters a status the inbox ranks above the rest.
  - `/` search always finds it.
- **Undo** reverses an archive, mark-read, snooze or rename, several steps back. A toast names what changed.

## The sidebar

In tmux, [follow mode](tmux.md#follow-mode) keeps the inbox in a pane on the left or across the top of every window, as you switch windows and sessions. When the pane is too narrow for columns, sessions are drawn as cards.

Without follow mode, the inbox is a scratch pane you toggle with a key, and it opens without a startup delay.

You can opt in to [saving the pane's size](tmux.md#saving-the-pane-size) whenever you resize it by its border or the keyboard; `Ctrl`+`s` saves it explicitly either way.

A [notes file](config.md#notes-under-the-sessions) of your own can sit under the sessions, such as tmux key hints while you learn them. `N` hides it.

## Other helpers

- [`lemonaid usage`](usage.md) shows how much of each Claude and Codex limit window is used, against the pace that would last until the reset.
  - `--watch` waits until usage crosses a configurable step, or is on track to run out early.
- [`lemonaid terminal vault-links`](vault-links.md) installs a rule in iTerm2 or WezTerm that opens a printed `.md` path in Obsidian when you click it. It matches paths under a `[brief] vaults` root, spaces in folder names included.
- [The Claude statusline](claude.md#custom-statusline-optional) shows the time, time since your last message, git branch, context use and vim mode.
- [Lemon presets and session shapes](config.md#independent-session-shapes-and-lemon-presets) choose a window layout separately from a lemon's harness and model, add startup flags, and show the resolved launch before it runs. [tmux session shapes](tmux.md#session-shapes-and-presets) start a named workspace with that layout; `lemonaid tmux new` still reads the older templates.
- An optional tmux [window status format](tmux.md#window-colors) keeps the status bar readable.
