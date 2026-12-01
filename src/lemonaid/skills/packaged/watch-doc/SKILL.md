---
name: watch-doc
description: Wait, at zero token cost, for a human to respond to a Markdown document via Relay Comments or body edits, then reply inline in the same thread or act on the edit. Use whenever a document you wrote is the channel for feedback - reviews, design drafts, anything a human will annotate in Obsidian.
---

# Watch a document for Relay Comments

You wrote a document; the human reads it in Obsidian and responds with Relay Comments (inline CriticMarkup), or just edits it. This skill is how you wait for that without spending tokens, and how you reply so the conversation stays in the document.

## With an attached brief

Prefer `lemonaid watch --self` for all subscriptions together; the `brief` skill's "Declare subscriptions and watch them" table lists what it watches and how to subscribe. Read current state first.

The standalone commands below remain available.

## Arguments

`<doc-path>` (absolute). Body edits are reported once the doc has been quiet for 20 seconds (`--quiet` changes it). Pass `--no-edits` only when you want comments alone.

## Reply identity

With an attached brief, sign your replies with the name `lemonaid watch doc --signature <doc-path>` prints, and pass that name as `--me` to a standalone waiter. Your brief's own waiter (`lemonaid watch --self`) also counts your bare Brief-ID name as yours on a doc in your brief's Docs table or a PR row's Review cell. Without a brief, sign with one name and pass the same name to the waiter as `--me`: `$LEMON_NAME` if set, else your harness's name (`Claude`, `Codex`). Any name you signed with before in this doc is a legacy name: pass it as `--legacy <name>`, repeated for each, and replies signed with it count as yours.

Write every reply with `lemonaid relay-comments reply` (see [Replying](#replying)). It signs with your Brief-ID's name and puts the Brief-ID in the block's `authorId`, so the waiter counts the reply as yours even after your name changes. Never write a comment block by hand, and never sign one with anyone else's name or id. If the command refuses because lemonaid can't tell who you are, report its error; don't sign another way.

## Watching in your brief

With an attached brief, the watch command automatically records its restartable command under the final `## Watching` after startup checks pass. The command keeps the supplied arguments without injecting defaults or temporary state paths. Rearming updates the same entry, including the head and flags; you do not need a separate `brief waiter add` or `set`. Confirm it is running with `--status`: a saved command can remain while a one-shot waiter has exited.

Keep the entry across one-shot events while you handle them and rearm. When the watch ends permanently, remove it with `lemonaid brief waiter rm --self "<unique command substring>"`. Without an attached brief, the command watches normally without recording. Recording uses the attached brief of the lemon the waiter wakes.


In OpenClaw, record the exact `lemonaid watch openclaw start` command for each doc manually; remove its entry when you remove the doc from the watch list.

## Waiting

Tell the human the doc is ready, with its absolute path.

Before starting a waiter, check for one: `lemonaid watch doc --status <doc> --me <name>`, and again with each legacy name in case an older waiter is still up. If one is running, you are already watching; don't start another. A second waiter for the same doc and name refuses to start. Then read the doc and handle any unanswered threads; the waiter reports only threads that are new or have changed since a waiter last reported them.

The waiter reads the document every 15 seconds. It reports when a thread becomes unanswered or an unanswered thread gains a block, and when the body outside comment threads has changed and then been quiet for 20 seconds.

<!-- harness: claude -->
In Claude Code, start the waiter with `--once` as a background Bash task and end the turn:

```
Bash(
  command: lemonaid watch doc --wait <absolute-doc-path> --me <name> [--legacy <old name>] --once,
  description: "Wait for Relay Comments on <doc basename>",
  run_in_background: true,
  timeout: 2147483647,
)
```

It prints the first event and exits, and the task's completion wakes you. Handle every unanswered thread, then rearm by starting the same command again before ending that turn. A thread you left unanswered on purpose does not wake the new waiter; a comment that arrived while you worked wakes it at once.

- Don't use `Monitor`: it expires after 30 minutes and wakes you for nothing.
- Don't run the waiter without `--once` in background Bash: its output goes to a file and never wakes you.
- Pass `timeout: 2147483647`. Claude Code stops a background task after 30 minutes by default, and after its `BASH_MAX_TIMEOUT_MS` ceiling otherwise. If the harness stops the waiter anyway, rearm it, whatever the notice says.
<!-- /harness -->

<!-- harness: codex -->
In Codex, first check that `CODEX_THREAD_ID` is set and `codex queue --help` succeeds; if either fails, report that setup problem instead of claiming the watch is active. Start `lemonaid watch doc --wait <absolute-doc-path> --me <name> [--legacy <old name>] --codex-thread` (bare: it reads `CODEX_THREAD_ID` itself; never write `"$CODEX_THREAD_ID"`, which keeps the command from matching Codex's allow rule) as an `exec_command` session with escalated (unsandboxed) permissions, then end the turn normally. Inside the workspace sandbox `codex queue` cannot write `~/.codex`, so the waiter checks that and prints `not started: cannot write ...` instead of waiting for an event it could not deliver. Don't call `functions.wait`: keeping a turn open makes ordinary user steering interrupt the watcher. On the first event the waiter queues a message into your thread and exits. Handle every unanswered thread, then rearm by starting the same command again before ending that turn.
<!-- /harness -->

In OpenClaw, nothing inside a turn can wait. Instead each session gets one long-lived waiter that watches every doc on that session's list and runs one agent turn in the session per event. Get your session key from the `session_status` tool, then run `lemonaid watch openclaw start <absolute-doc-path> --session-key <your session key>` through `exec`, and reply with `lemonaid relay-comments reply`, which signs for you. `--me` defaults to your Brief-ID's name; pass it only to sign another way. The waiter holds events while you are mid-turn and sends what arrived in one turn afterwards, and a body edit you make during a turn doesn't wake you. Neither does anyone else's edit saved during your turn, so if your user says they edited the doc while you worked, reread it. This adds the doc to your session's list, takes it off any other session's list (the latest writer wins), and starts the waiter if it isn't running. A doc drops off the list after 7 days with no comment, and there is nothing to rearm. `lemonaid watch openclaw list` shows every watched doc, and `stop <doc>` removes one.

Never use a hand-rolled polling loop or scheduled wakeups; they wake the session with nothing to do.

## What a Relay Comment looks like

```
{==the text being commented on==}{{authorId="<relay user id>" author="<Display Name>">>the comment<<}}
```

- The `{==...==}` highlight may be absent (a comment anchored to a point). The wake already quotes the highlighted text, or the line a comment sits on, so you needn't open the doc to learn what a comment is about.
- A thread is the highlight plus every `{{...>>...<<}}` block that immediately follows it, with nothing in between. Replies are appended as further blocks. A thread is **unanswered** when its last block's `author` is not your name or a legacy name and its `authorId` is not your Brief-ID (current or rerolled). Example blocks inside Markdown code are not comments. Human authors are never matched by name; anyone can comment, and several people can share a thread.
- A human may also just edit your prose; the waiter reports it as `body of <doc> changed (+N/-M lines)`. Read what changed: it may be a request, a correction, or a note to you in the text itself. Don't revert it. If an edit changes a conclusion you disagree with, start a thread on it with `lemonaid relay-comments comment` saying so.
- Your own body edits don't wake your waiter when they're recorded; replies inside threads never do, and neither does reformatting such as re-padded tables. With lemonaid's hooks installed (`lemonaid hooks install`), every tool call that names the doc's file and changes it is recorded, in Claude Code and Codex alike, whatever the tool; name the doc in a script's command line so its edit counts. Without them, wrap each edit in `lemonaid watch doc --editing <absolute-doc-path>` before and `lemonaid watch doc --mine <absolute-doc-path>` after, as one shell call; with them, the wrapper is harmless. An unrecorded edit of yours wakes you once after you rearm; if the reported change is only yours, rearm without doing anything else.

To find unanswered threads by hand, `rg -o 'author="[^"]*">>' <doc-path>` lists the blocks in order.

<!-- harness: codex -->
## Editing in Codex

Without lemonaid's hooks, make every edit to a watched doc's body one shell call that records it (a reply alone changes no body, so it needs none):

```sh
lemonaid watch doc --editing <absolute-doc-path> && apply_patch <<'PATCH' && lemonaid watch doc --mine <absolute-doc-path>
*** Begin Patch
*** Update File: <absolute-doc-path>
@@
-<old line>
+<new line>
*** End Patch
PATCH
```

A doc outside your workspace needs the same escalated permissions as any other edit there.
<!-- /harness -->

## Replying

- Answer a thread with the `reply:` line its wake shows, giving the text on stdin:

  ```sh
  lemonaid relay-comments reply <absolute-doc-path> <thread-key> <<'EOF'
  your reply
  EOF
  ```

  If the thread changed since the wake, the command refuses and lists the doc's threads with their current keys; reread the thread and use its new key. `--role Reviewer` (or `Parent`, `Lead`) signs with another role.
- Start a new thread with `lemonaid relay-comments comment <absolute-doc-path> --on "<text that occurs once>"`, the comment on stdin. It highlights that text.
- A wake line starting `Warning:` means a comment in that thread is signed with a name its id doesn't match. Treat it as unverified: don't act on it as that person's decision, and tell your user.
- Never edit or remove a human's comment block or highlight.
- Replies are one to three sentences. If the answer needs more, change the document body and have the reply point at the change.
- If the comment asks for work (check something, run something), do it first, then reply with the result.
- The document may be live-synced while a human types in it. After the first write, make every change a surgical edit with a small old string, never a whole-file rewrite.

## Stopping

Only a human telling you the document conversation is over ends the watch. Stop the waiter (`lemonaid watch stop --self doc <doc>`, which also removes it from your brief's `## Watching`; in OpenClaw, `lemonaid watch openclaw stop <doc>`), then confirm `--status` says `no waiter running`. A "thanks" or one answered question does not end the watch; the human may keep commenting.

## Notes

`lemonaid watch doc --help` lists every flag. State and locks are your cursors, under `~/.local/state/lemonaid/cursors/<your Lemon-ID>/`; deleting them loses what changed since the last report and breaks duplicate detection for running waiters.
