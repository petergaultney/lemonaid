# OpenClaw Integration

Lemonaid supports [OpenClaw](https://openclaw.ai/), the open-source personal AI assistant, in two ways:

- **Gateway sessions as lemons.** On the machine running OpenClaw's gateway, each session (a Matrix room, a Signal chat) can be a lemon with a brief, mail and watchers. See below.
- **Following a TUI session** from your inbox, described from [How It Works](#how-it-works) on.

## Gateway sessions as lemons

OpenClaw is two things to lemonaid, kept apart:

- **The harness** is the gateway. It runs each turn, and a session's identity is its session key, such as `agent:main:matrix:channel:!room:server`. Lemonaid lists sessions with `openclaw sessions --all-agents --json` and wakes one with `openclaw gateway call agent`.
- **The front end** is the chat room the session lives in (`openclaw-chat`). Showing the lemon does nothing. Prompting it, as the web grove's lemon page does, sends the text with `chat.send`, which the session takes as its user's. A command a session runs is in this front end, so `lemon start` from it opens a new session beside it.

### Registering a session

Run this inside the session, with the key its `session_status` tool reports:

```sh
lemonaid openclaw register --session-key 'agent:main:matrix:channel:!room:server'
```

The session's inbox row is `openclaw:<session key>`. A shell command OpenClaw runs carries the Codex thread underneath the session (`CODEX_THREAD_ID`) but nothing naming the session, so registering records that thread, and `--self` commands from the session find their lemon by it. OpenClaw starts a new thread after a reset or compaction; `--self` then refuses with a reminder to register again, rather than mistaking the session for a Codex lemon.

With [lemonaid's plugin](#lemonaids-plugin) installed, each command a session runs through OpenClaw's `exec` tool carries the session key (`OPENCLAW_SESSION_KEY`), and needs no registration: `--self` finds the lemon by that key first, whatever model runtime the session uses. Without it, `--self` falls back to the Codex thread. Either way, a session never acts on another row by its id or channel in place of itself.

A lemon that registers another session, such as one it spawned, keeps its own thread: the other session keeps whatever thread it had. If a thread was given to the wrong session, run the command inside the right one with `--claim` to take it back.

### Starting a lemon from a session

Run inside a session, `lemonaid lemon start` opens a new session of the same agent instead of a terminal window:

```sh
lemonaid lemon start --brief <brief> --parent self
```

The new session is an ordinary one, as the dashboard's New Session makes (`agent:<agent>:dashboard:<id>`), not a subagent: OpenClaw doesn't announce its runs to the session that started it or tell it about the new session's messages. Its parent is lemonaid's alone, and hears only of its brief's status. Lemonaid registers it, attaches the brief, and sends the first prompt with `chat.send`; that prompt first asks the session to register itself, which binds the Codex thread its `--self` commands carry. `--preset`, `--shape`, `--docs`, `--lemon-arg` and `--dry-run` are refused, since the session runs its agent's own model and docs.

`lemonaid brief handoff --to openclaw` moves a brief into a new session the same way, once the outgoing lemon has written its `## Handoff`. That replaces a session OpenClaw started as a subagent with an ordinary one: run it with `--source <Lemon-ID>` for the subagent's lemon. A lemon archived as quiet can be handed off; the request restores it. The outgoing lemon stays archived after the handoff, even when its old session gets another message.

### Every conversation in the grove

```sh
lemonaid openclaw sync [--days 90]
```

makes each conversation session someone wrote in during the last 90 days a lemon: Matrix rooms, Signal, WhatsApp and Telegram chats, and each agent's main session. A heartbeat or cron turn is not a message, so a main session only heartbeats have run in is no lemon, and a heartbeat brings back no lemon you archived. Cron runs, worker sessions and the threads within a chat, each a session of its own, are left out. A lemon runs in its agent's workspace and is named for its agent and chat (`Ada - Signal`, `Ada - room r00mA1`); an agent made for one room takes the agent's name, and its main session is `<agent> - main`. In the grove each conversation is its own tree, though many share a workspace; the grove window's list leaves its long session id out of the title, and shows it in the tree's card on hover. Renaming one in lemonaid keeps your name. When a conversation goes quiet, the sync archives its lemon, unless it has a brief; it comes back when the conversation does. A lemon you archive yourself, from the grove or the inbox, comes back when its conversation gets a new message, as other lemons do. Each lemon's age counts from its conversation's newest message, sent or received, including one a cron job or another session posted into it; tool calls and heartbeats don't count.

The sync also binds each conversation's lemon to the Codex thread running it, which OpenClaw's Codex plugin records in OpenClaw's state database (`~/.openclaw/state/openclaw.sqlite`), so `--self` commands from the session find their lemon without registering, and find it again after OpenClaw moves the session to a new thread, within a minute. That record is the plugin's own and not a published interface; if it is missing or reads differently, the sync logs it and a session registers itself as above.

Archiving a session in OpenClaw (`openclaw sessions archive`, or the Control UI) archives its lemon, whoever registered it and whether or not it has a brief, as closing a Claude or Codex session does. When OpenClaw restores the session, by hand or because a new message arrived in its room, the lemon comes back as it was.

To keep it current, run

```sh
lemonaid openclaw observe [--days 90] [--every 60]
```

on the machine running the gateway, as a systemd user service beside the gateway's. It syncs once a minute until stopped, and logs a sync that fails rather than exiting. Without [lemonaid's plugin](#lemonaids-plugin), it also keeps a connection to the gateway open and records each session's turn from its events, so every grove shows an OpenClaw lemon as working from its turn's first event until it ends or fails; a dropped connection is opened again on the next round. With the plugin installed, the plugin reports turns and the observer only syncs. When a turn ends or fails, its lemon's row goes unread, as a Claude lemon's does when it stops, unless the turn's final message matches `[inbox] auto_read`; either way the lemon's age counts from then. The same final message goes through the end-of-turn rule check (see [rules.md](rules.md#openclaw-lemons)). This needs the `openclaw` extra. Nothing else runs the sync: the web grove (`lemonaid stand serve`) shows what it finds, but serving the grove doesn't start it, and observing doesn't need the grove.

Each round, the observer also looks for a message the gateway accepted without starting a turn for it. OpenClaw keeps such a message in the conversation and logs nothing at its default level, so the lemon would look idle while you wait. A message more than 90 seconds old that arrived after the lemon's last recorded turn, and is still the newest thing in its conversation, marks the lemon deaf, with the message's time as the reason, as the inbox shows a Codex lemon that holds messages it never starts a turn from. The mark clears once a turn starts or ends.

### Briefs, mail and watchers

Once registered, the session uses briefs like any lemon: `lemonaid brief attach --self <brief>`, `lemonaid brief id --self`, and the rest. `lemonaid watch --self --push` starts its scout in the scout host, which turns each batch (mail, doc comments, PR events, children) into one gateway turn in the session. `lemonaid tell` to the lemon starts the scout if none runs.

OpenClaw runs a session's turns one at a time, so the scout holds every batch while the session is mid-turn, as the plugin or the observer records it, and from the moment the gateway accepts a turn the scout sent. With neither running, nothing holds the batches. Each batch that arrives while the lemon is busy goes in one turn once it is idle.

A lemon's own edits to a doc it watches don't wake it. With the plugin, they are recorded per tool call, as Claude Code's and Codex's hooks record them, so someone else's edit during the lemon's turn still wakes it. Without the plugin, any body change the scout sees appear while a turn runs counts as the lemon's own, someone else's included.

When the command that starts the scout host runs inside a systemd service (as the gateway's shell commands do), the host gets a transient user unit of its own, so a gateway restart doesn't stop it.


### Ending a lemon

`lemonaid lemon end <Lemon-ID>` ends an OpenClaw lemon whose brief says `done`, as it does any other: its inbox card is archived and its brief goes to the attic. It has no harness process or pane of its own to stop, since the gateway runs a session only during a turn. Instead its doc watches stop, and its session is archived in OpenClaw (`openclaw sessions archive`), never deleted, so the transcript stays. A new message in the session restores it and brings the lemon back. Run it on the gateway's machine; if the gateway can't archive the session, the rest still happens and the output says so.

### Lemonaid's plugin

OpenClaw's gateway runs typed plugin hooks for a session's turns and tool calls. Lemonaid ships a small plugin that hands each of them to `lemonaid openclaw hook`, as Claude Code and Codex run `lemonaid hooks`:

- `llm_input` records the session's turn as running, renewed at most once a minute from its tool calls.
- `agent_end` records the turn as over. It marks the lemon unread unless the final message matches `[inbox] auto_read`, runs the end-of-turn rule check, and keeps a failed turn for the lemon's page.
- `before_prompt_build` gives the turn the session's [docs](#docs).
- `before_tool_call` and `after_tool_call` record a tool call's edits to a doc the lemon watches, and refuse a quiet `git push`, as lemonaid's Codex hook does. `before_tool_call` also gives the call its triggered docs. They start lemonaid only for a call that names a watched doc or a push, or that a doc's trigger could match.
- `after_compaction` tells lemonaid that the session's next turn begins a new context window.
- `resolve_exec_env` sets `OPENCLAW_SESSION_KEY` on each command the session's `exec` tool runs, so `--self` finds its lemon without registering.
- `gateway_start` ends every OpenClaw lemon's turn, since a gateway that has just started runs none.

On the machine running the gateway, run

```sh
lemonaid openclaw plugin install
```

It copies the plugin to `$LEMONAID_STATE_DIR/openclaw-plugin/` (default `~/.local/state/lemonaid/openclaw-plugin/`), links it into OpenClaw with `openclaw plugins install --link --force` (`--force` confirms a local source), and sets `plugins.entries.lemonaid.hooks.allowConversationAccess`, which `llm_input` and `agent_end` need. Then it reloads the plugin. Run it again after upgrading lemonaid: it reloads the plugin only if the copy changed. `lemonaid openclaw plugin status` says whether the gateway runs a plugin from another lemonaid version, which each hook call reports, and `lemonaid openclaw plugin uninstall` removes it.

#### Docs

With [`[docs] roots`](config.md#docs) set, the plugin gives an OpenClaw lemon its [docs](doc-delivery.md) as a Claude Code or Codex lemon gets them, at the points OpenClaw lets a plugin add to a session's context. Install the plugin after setting the roots: the plugin reads the docs index that `lemonaid.json` names, and it names none without roots.

Set `[docs] mode = "packages"` too; a brief's `docs-mode` doesn't apply to an OpenClaw lemon. In the default `classic` mode a lemon is given only the packages and triggers that name its group or its lead, and the rest are only logged, since a classic lemon's always-loaded docs come from `[docs] classic`, which lemonaid can't give an OpenClaw session. Whatever OpenClaw itself loads into every session stays as it is.

```toml
[docs]
mode = "packages"
roots = ["~/notes/lemons"]
```

What the lemon sees, and when:

- **Its packages, at the start of a context window.** A window begins at the session's first turn, at the first turn after a compaction or a failed turn, and at a turn whose OpenClaw session ID differs from the last turn's, as after `/new` or `/reset`. That turn starts with the docs of every package for the lemon, before the user's message. Later turns in the window start with only the docs it lacks, such as a doc added to one of its packages.
- **A `prompt` trigger's doc, at the turn whose user message matches.** It comes at the start of that turn, with any package docs.
- **A `before` trigger's doc, as a refused tool call.** The call's first match in each window is blocked, with the section as the reason; the next call goes through.
- **Any other trigger's doc, during the turn that made the call.** The plugin steers it into the running turn, where the lemon reads it at its next step, after the call returns. When the turn has already ended, it is queued for the next turn's start, for up to a day.

Each doc is given once per window, so a lemon that runs a matching command twice gets it once. When OpenClaw builds one request's prompt again, for a retry or a refreshed thread, the plugin gives the rebuilt prompt the same context. A `write` to a file that isn't there yet matches `create` triggers before it runs. Package docs are in the turn's prompt, which stays in the transcript until a compaction, so a later turn has them without their being given again. A compaction that keeps the session's model thread still begins a window: the summary may have dropped them.

A `prompt` trigger sees the user's message as OpenClaw gives it to the turn. A command trigger matches the `command` of an `exec` call, and an `edit` trigger the path of a `write` or `edit` call or the files of a patch. `lemonaid docs show --self` reads `OPENCLAW_SESSION_KEY`.

OpenClaw doesn't promise to deliver every hook. A missed `agent_end` leaves the lemon working until its next turn ends, or for 20 minutes. A missed `llm_input` shows it idle until a tool call renews the turn, and a missed tool call's edit wakes the lemon once, as when Claude Code's hooks miss one.

## How It Works

1. **Session registration** - Register from within the TUI using `!lemonaid openclaw register`
2. **Activity updates** - The watcher monitors the session and shows what OpenClaw is doing
3. **Turn-complete detection** - When the agent finishes (`stopReason: "stop"`), notification is marked as needing attention
4. **Auto-dismiss** - When you provide input, the notification is marked as read

## Setup

### Quick Start (Recommended)

From within your OpenClaw TUI session, run:

```
!lemonaid openclaw register
```

This registers the current session with lemonaid and captures the TTY for tmux pane switching. You only need to do this once per session.

**Why this works:** OpenClaw's `!` prefix runs shell commands as a child of the TUI process, which means the command inherits the TUI's terminal context (TTY). Hooks that run in the gateway can't capture the TTY, because they run in a separate process; turns and tool calls are another matter (see [Lemonaid's plugin](#lemonaids-plugin)).

### Hook-Based Registration (Optional)

You can also set up a hook to auto-register new sessions, though this won't capture the TTY (uses cwd-based pane matching instead).

Create `~/.openclaw/hooks/lemonaid-notify/HOOK.md`:

```markdown
---
name: lemonaid-notify
description: Register OpenClaw sessions with lemonaid inbox
metadata:
  openclaw:
    emoji: "🍋"
    events:
      - agent:bootstrap
---
```

Create `~/.openclaw/hooks/lemonaid-notify/handler.ts`:

```typescript
import { exec } from "child_process";
import type { HookHandler } from "@openclaw/sdk";

const handler: HookHandler = async (event) => {
  const sessionId = event.context?.sessionKey || "";
  const cwd = event.context?.workspace || process.cwd();
  const cmd = `lemonaid openclaw notify --session-id "${sessionId}" --cwd "${cwd}"`;
  exec(cmd, (error) => {
    if (error) console.error("lemonaid notify failed:", error);
  });
};

export default handler;
```

Enable with: `openclaw hooks enable lemonaid-notify`

**Note:** Hook-based registration runs in the Gateway process, not the TUI, so it can't capture the TTY. Use `!lemonaid openclaw register` from the TUI after the hook creates the entry to add the TTY.

## Session Storage

OpenClaw stores sessions at:
- **Sessions**: `~/.openclaw/agents/<agentId>/sessions/<sessionId>.jsonl`
- **Index**: `~/.openclaw/agents/<agentId>/sessions/sessions.json`
- **Config**: `~/.openclaw/openclaw.json`

## CLI Commands

```bash
# Register current session (run from TUI with ! prefix)
!lemonaid openclaw register

# Manually add a notification
lemonaid openclaw notify --session-id <id> --cwd /path/to/project

# Mark a session as read
lemonaid openclaw dismiss --session-id <id>
```

### Shell Shortcut

OpenClaw's `!` commands run in `/bin/sh`, not your normal shell, so aliases won't work. If `!lemonaid openclaw register` is too long to type, create a short wrapper script:

```bash
mkdir -p ~/bin && cat > ~/bin/lreg << 'EOF'
#!/bin/sh
exec lemonaid openclaw register "$@"
EOF
chmod +x ~/bin/lreg
```

Make sure `~/bin` is in your PATH, then from the OpenClaw TUI: `!lreg`

## Remote Sessions (SSH)

If OpenClaw runs on a remote machine (e.g., sessions stored on a gateway server), lemonaid can read session files via SSH.

### Setup

Add to `~/.config/lemonaid/config.toml`:

```toml
[openclaw]
remote_host = "my-server"  # SSH host where session files live
```

The value is passed directly to `ssh`, so it supports `user@host` format (e.g., `"me@my-server"`). You can also configure the user in `~/.ssh/config` instead:

```
Host my-server
    User me
```

`user_session` names the OpenClaw session that reaches you, such as the one for your direct messages to the agent. A [doc waiter](watch.md) tells a lemon it wakes to hand you anything outside the doc there; without it, the lemon is told nothing about reaching you.

```toml
[openclaw]
user_session = "agent:main:<channel>:direct:<peer>"
```

With `remote_host` enabled, registration prefers the most recent remote session that is not
already registered to a different OpenClaw TTY. You can also target a specific session with
`lemonaid openclaw register --session-id <id_or_prefix>`.

### SSH ControlMaster (Recommended)

The watcher polls every 0.5s. To avoid opening a new SSH connection each time, configure connection multiplexing in `~/.ssh/config`:

```
Host my-server
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 600
```

Create the sockets directory: `mkdir -p ~/.ssh/sockets`

The first `ssh my-server` opens a real connection. Subsequent ones reuse the socket (near-instant).

### How It Works

- **Registration**: `!lemonaid openclaw register` SSHes to the remote host, lists recent sessions, and picks the best candidate for the current TTY.
- **Polling**: The watcher reads session file tails via `ssh <host> "tail -c 65536 '<path>'"` each cycle.
- **TTY/pane switching**: Still works because the TUI runs locally — only the session files are remote.

## Troubleshooting

### Sessions not appearing

1. Check OpenClaw is storing sessions in `~/.openclaw/agents/`
2. Verify session files exist with `ls ~/.openclaw/agents/*/sessions/*.jsonl`
3. For remote: `ssh my-server "ls ~/.openclaw/agents/*/sessions/*.jsonl"`
4. Check watcher logs: `grep openclaw /tmp/lemonaid.log`

### Activity not updating (local)

The watcher reads the last 64KB of each session file. If sessions are very large, activity detection may lag.

### Activity not updating (remote)

1. Verify SSH works: `ssh my-server "tail -c 100 ~/.openclaw/agents/*/sessions/*.jsonl"`
2. Check for SSH timeouts in logs: `grep "ssh.*timed out" /tmp/lemonaid.log`
3. Ensure ControlMaster is configured (see above) to avoid connection overhead

## Technical Notes

- Channel format: `openclaw:<session_id_prefix>`
- Entry types watched: `message`, `custom_message`, `compaction`
- Dismissal triggers: assistant/user messages, `custom_message`, and `compaction`
- Turn-complete detection: `stopReason: "stop"` in assistant messages marks notification as needing attention
- Logs: `grep openclaw /tmp/lemonaid.log` (uses `openclaw.watcher`, `openclaw.notify`, `openclaw.ssh` logger names)

### TTY Detection

OpenClaw TypeScript hooks run in a Node.js process that doesn't have a TTY directly attached. To enable tmux pane switching, lemonaid walks up the process tree to find an ancestor shell's TTY. This uses the `ps` command which works on both macOS and Linux.

If TTY detection fails (e.g., very deep process nesting), lemonaid falls back to matching panes by working directory. This fallback may be ambiguous if multiple sessions share the same cwd.
