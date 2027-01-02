# Briefs

A brief is a Markdown file that says what one lemon is working on. It lives in `~/.lemons/brief/` ([where briefs live](home.md)).

Attaching a brief to a lemon gives the lemon a stable Lemon-ID, such as `SkullHen.billing-retries`, which you and other lemons use to address it. The brief labels it Brief-ID; it is the same ID.

The ID survives resumes, renames, and a move to another assistant program (a harness, such as Claude Code or Codex). The lemon's mailbox, parent link, groups and watchers all stay attached to it.

A brief has a few parts lemonaid reads:

- **Status** says whose move it is ([brief status](brief-status.md)).
- **`## Now`** and its **`### Needs`** section: what the lemon is doing, and what it wants from you.
- **`## PRs`**, **`## Docs`** and **`## Watching`:** what the lemon is waiting on, which its [watcher](watch.md#a-briefs-subscriptions) wakes it for.

The default statuses, and whose move each means:

| Status | Whose move |
|---|---|
| `alert`, `blocked`, `merge`, `approve` | yours |
| `outside` | someone outside the grove's (named under `### Waiting on`) |
| `running`, `done` | nobody's |
| none | lemonaid shows whether the lemon is active, idle, deaf or dead |

Lemons keep their own briefs current with the `brief` [skill](skills.md) and the commands in [lemonaid for lemons](for-lemons.md#briefs).

## Reading a brief

Press `b` on a session in `lma` to read its brief without switching to the lemon. You see its name, Lemon-ID, parent, Status, what it needs from you, and the rest of `## Now`.

With [`[brief] pr_state`](config.md#brief) set, the brief also shows the live state of each PR it names. `lemonaid brief show` prints the same from anywhere, including a finished worker's `## Executive Summary of Results`.

When something the lemon needs links to a section of a document, that section appears under it. `a` answers it: in its thread if a thread asks it, else in the lemon's mailbox.

In tmux, the brief opens in a popup. When the [sidebar](inbox.md#the-sidebar) follows on the left, it opens in place of the inbox instead, and keeps keyboard focus there.

The brief in the sidebar stays open as you move between lemons, by the grove or otherwise, and shows each one you land on. A line above it counts every lemon by status, and a status's badge pulses when a lemon's brief enters it.

To open the brief from a lemon's own pane with `prefix+b`, add that binding from [keys that work from any pane](tmux.md#keys-that-work-from-any-pane).

With [`[tui] brief_status = true`](config.md#tui), each inbox card is coloured by its brief's status and shows what the lemon needs from you or is waiting on, and how long it has held that status.

The name half of a Lemon-ID (`SkullHen` in `SkullHen.billing-retries`) is bold wherever IDs are listed. `[tui] brief_names_in_inbox = true` also shows it after the session name.

## Threads in a brief

Type a question to a lemon while you read its brief, and it answers in the brief. That starts a thread: press `t` in a terminal brief view, or *Start a thread* atop the brief on a [lemon's page](stand.md).

Lemonaid adds the thread to the brief's `## Threads`, where the question shows as unanswered, and sends it to the lemon's mailbox. Each side's words stand under a line saying who wrote them and when, and the views set yours apart from the lemon's:

```markdown
## Threads

### T1: Why does the retry wait 30 seconds?

#### Ada (2026-12-24 14:50)

Why does the retry wait 30 seconds?

#### MotorHoe (2026-12-24 14:58)

The server's limit resets every 30 seconds.
```

Your name is the first of [`[brief] responsible_parties`](config.md), else your account's. The `###` line is the start of your question, cut to 70 characters.

Under each thread the views say whose move it is: *No answer yet* while the lemon owes a reply, and *Waiting for you* when it asked you something.

- **Reply** with `R` in a terminal brief view, once `v` has gone to the thread, or the *Reply* button on a page. That opens a collapsed thread, and the lemon owes a reply again.
- **A lemon can start a thread too,** with `lemonaid brief ask`. A bullet under `### Needs` points to it, such as `- T5: Merge #12 now?`, and answering that bullet with `a` replies in the thread. The lemon's turn can end while it waits for you.
- **A lemon can settle a thread** that needs nothing more from it, such as a remark that wasn't a question. The thread collapses and says *Settled*, with the lemon's reason, and stays until you delete it. Your next reply opens it again.
- **From chat:** start a message with `t:` and a space, as in `t: why 30 seconds?`. It reaches the lemon as you typed it, and lemonaid also saves it as a thread and tells the lemon to reply there. This needs [lemonaid's hooks](for-lemons.md) in Claude Code or Codex, on the stand's message box too. OpenClaw and OpenCode don't have it.

The brief says how a thread stands in lines above its first turn:

```markdown
### T1: Why does the retry wait 30 seconds?

_Collapsed_

_Settled (2026-12-24 15:10): a remark, not a question_
```

The lemon's turn doesn't end while a thread waits for its reply, where its harness lets lemonaid hold it:

| Harness | While a thread waits for the lemon |
|---|---|
| Claude Code, Codex | The Stop hook sends the lemon back, up to five times in one turn. Its next turn is held again. |
| OpenClaw | The turn is sent back once. |
| OpenCode | Nothing holds the turn: the lemon has the message, and the thread shows *No answer yet*. |

Answers show as Markdown. `v`, or the *Threads* button on a page, goes to them. Collapse a thread once you have read it, with `z` or a click. The brief keeps that, so it is collapsed everywhere, until either of you writes in it again. `X`, or *Delete* beside a thread on a page, removes it all for good. Deleting a thread one of you still waits on tells the lemon it is withdrawn.

## Editing a brief

`e` in `lma`, or `lemonaid brief edit <lemon>`, opens a lemon's brief in your editor, from the inbox or from the brief you are reading.

You edit a copy. When you quit, lemonaid merges it with whatever the lemon wrote meanwhile, and tells the lemon what you changed.

Lemons edit their briefs with [commands](for-lemons.md#editing-a-brief) rather than by hand:

- `brief section` replaces any heading's body, and `brief bullet` changes one bullet.
- `brief pr` and `brief doc` keep the watched PR and document tables, and `brief waiter` edits `## Watching`.
- `brief migrate` moves legacy Next, PRs, Docs and Done headings out of `## Now`.
- `brief check` finds what a hand edit broke, and Claude's Stop hook runs it.

A brief keeps its metadata (Lemon-ID, status, parent, who asked for it, who edited it) in YAML frontmatter. Older briefs with header lines convert on their first edit.

## Commenting on a brief

With a [document plugin](doc-plugins.md) for a comment tool that keeps comments in the file, such as marj, comments you add to a brief wake its lemon, which answers in the thread. The brief's views leave the comments out, and the lemon's own edits keep them. The stand's brief pane can add them from a phone ([stand](stand.md#commenting-on-a-brief)).

## Starting lemons with briefs

`lemonaid brief new --child` writes a brief for a lemon that hasn't started yet, with its parent filled in. `--template review` writes a PR reviewer's brief with its waiters, and your own templates go in `~/.lemons/brief-templates/`.

Start the lemon with either of:

- `lemonaid lemon start --brief <file>`, which runs a preset's lemon command beside you (a new tmux window or WezTerm tab) or in `SESSION:WINDOW`, with the brief, a parent and a name. It never starts over a live process, and it takes Codex past its trust and update prompts.
- [`lemonaid place open --brief <file>`](places.md), which first makes a directory and a terminal session for the work.

[Parent links](lineage.md) record who handed whom the work, [groups](groups.md) gather lemons that belong together, and [tasks](tasks.md) record who owes the next move.

## Moving a brief to another harness

A handoff lets a different assistant program pick up a lemon's work from its brief. The new lemon keeps the Lemon-ID, so its mail, parent and watchers follow it. Use one to move work from Claude to Codex or back, or to give a lemon a fresh session.

`lemonaid brief handoff --to <harness or preset>` starts one, on another model with `--model`. In the inbox, `Alt+h` picks the destination and asks you to confirm ([the handoff key](keybindings.md#harness-handoff)). `--source LemonAce` (or a full ID) picks which lemon to move.

For a Claude or Codex destination in tmux, the new harness replaces the old one in the same pane once it is ready. No second lemon or extra window is left behind, and the old session stays available under its original ID. If the cutover fails, the old session resumes in its pane.

For an OpenClaw destination, the new lemon starts as an OpenClaw session on the gateway's machine. The old pane is left with a placeholder that names the handoff and the old session's resume command ([OpenClaw handoffs](for-lemons.md#harness-handoff)).

What lemonaid checks along the way is in [how a handoff works](handoff.md).

A handoff from Claude to Claude, or Codex to Codex, gives the lemon a fresh session in the same pane, as `/clear` does in a Claude lemon.

Recovery hands off from saved context, without asking the outgoing lemon for a last turn. It replaces the verified outgoing process in its pane. Choose it by hand in the inbox, or pass `--recover --yes`; lemonaid doesn't detect exhausted credits or choose recovery for you.

Outside tmux:

- If you pressed Ctrl-Z to get back to your shell, run the same command there. Lemonaid finds the stopped harness on that terminal and starts the replacement there once its handoff brief is written.
  - If more than one stopped process could be the harness, it refuses rather than guess.
- With no live pane at all, pass `--brief FILE` to name the source. `lemonaid brief handoff status` then gives you the command that starts the new harness, which you run yourself ([the staged handoff](for-lemons.md#harness-handoff)).
