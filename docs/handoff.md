# How a handoff works

What lemonaid checks and does when a brief moves to a new harness session. To run one, see [moving a brief to another harness](briefs.md#moving-a-brief-to-another-harness) and the [commands lemons use](for-lemons.md#harness-handoff).

## Replacing the old process

With a live tmux pane, lemonaid first checks that the outgoing session has a usable resume command and that its brief is stable and passes `brief check`. It then replaces the outgoing process in that pane. The pane and window IDs don't change.

After replacement, tmux keeps the pane if the target exits. A target that exits, or doesn't accept in time, has the original harness resumed in that pane with its configured resume command. If another process has taken the pane by then, lemonaid leaves it alone and reports that manual recovery is needed. The pane's previous exit setting is restored after a successful transfer.

`--recover` checks the recorded native session, the exact process generation, terminal ownership and other jobs before it sends SIGTERM to the outgoing process. If ownership is missing or ambiguous, it stops nothing.

For an OpenClaw receiver, the background handoff process does the stop and the start, since a command running in the sender's terminal can't stop it. `brief handoff ready TOKEN` only records that the outgoing lemon is ready. The outgoing harness is terminated and confirmed gone, and the pane's shell replaced by the placeholder, before the receiver starts. An outgoing OpenClaw session is not stopped, since it runs only when sent a turn; its lemon is archived when the receiver accepts.

## Acknowledgements and state

The command prints JSON with a durable token and phase. `brief handoff status TOKEN` reports what is still missing, and can resume coordination after an interruption. Concurrent status calls and the background coordinator take turns on a token, so they replace the outgoing process only once. A ten-minute deadline stops automatic coordination. A failed handoff releases the brief for a new request after the source is resumed.

Claude's submit hook and the Codex transcript detect a typed `lemonaid handoff ready TOKEN` or `lemonaid handoff accept TOKEN`. The CLI `ready` and `accept` verbs use the same checks. The token is required, and an inherited token must match if present. The handoff waits for the target's inbox row before transferring state.

While a handoff is pending and unexpired, Claude's Stop hook lets the outgoing session stop its mailbox waiter; brief validation still runs. If the handoff fails before replacement, the usual waiter requirement returns and lemonaid prompts the outgoing Claude, in its original pane, to rearm.

After both acknowledgements, one transaction moves the brief and manual inbox state and archives the old channel. The new channel keeps its own notification and session metadata. An active snooze carries over, with its wake time and through-turns setting. The outgoing session's real title carries over if the new channel still has a placeholder title; a title supplied by the new harness wins. Both transcripts and session IDs stay intact. Resuming the old session by its original ID reclaims the brief and manual state without stopping the replacement.

A named preset given to `--to` selects the command; the backend it resolves to decides session identity and acceptance. Handoffs into Codex also work when the working directory has Unicode characters in its name.

## From a shell, after Ctrl-Z

Lemonaid requires exactly one attached live lemon and one stopped process group for that harness on the controlling terminal. It doesn't depend on shell functions, job-table commands or startup files. It resumes the stopped process group directly. Before transferring foreground ownership it saves the terminal settings it inherited from the shell, and it restores them after a return or rollback.

Isolated PTY tests run this from `sh`, Bash, fish and xonsh 0.22.8. They cover process order, foreground ownership, a TUI that restores the shell's mode before stopping and re-enters cbreak mode on `SIGCONT`, target exit, and rollback when the target leaves the terminal raw. They don't cover Claude's or Codex's own suspend and resume; live trials in both directions succeeded on 2026-10-06.

Under xonsh 0.22.8 on macOS, `fg` resumed a mock Python TUI while leaving its native child stopped, so don't use `fg` there during a handoff. Lemonaid's direct process-group resume woke both.

## Staged by hand

Without a live tmux pane, status prints a `start_command` and `start_prompt` once readiness passes. The command starts the destination harness in the outgoing working directory, with the configured template's command, or plain `claude` or `codex` when no template is configured. `--brief FILE` must name a brief with exactly one attached outgoing channel.
