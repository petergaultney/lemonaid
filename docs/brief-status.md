# Brief status: what a lemon sets and what lemonaid derives

A brief's `Status:` line (`status` in its frontmatter) is for states that need the lemon's judgment. Whether the
lemon is busy or idle is something lemonaid can see for itself, so it no longer
asks lemons to write it down.

## What a brief may say

`Status:` holds one configured status word, or is left out. Every status says the next move isn't the lemon's own. `lemonaid brief statuses` lists the words with when to use each; the defaults are:

| Status | Whose move |
|---|---|
| `alert` | the user's move is needed and harm grows while it waits |
| `blocked` | the user can act now |
| `running` | nobody's; the lemon is minding a long process |
| `merge` | only the user's merge remains |
| `approve` | the user's approval of a teammate's PR |
| `outside` | someone outside the grove: a teammate, a maintainer, an outside party |
| `done` | nobody's; the work is finished |

`outside` needs a bullet under `### Waiting on` that names who has the next move, as `Caleb: changes on #674`; `brief check` and `brief status` refuse it without one, and wherever a surface shows the status word (the inbox card, `brief show`, the web pages, the grove's lists) an `outside` lemon shows that name in its place, in the `outside` color, cut to its first name where it does not fit; the status is still `outside` everywhere else, and a hover shows it on the web pages. The name is the label before the first colon of the first bullet, ignoring colons inside links and URLs, and only when it is at most four words. That cap is a heuristic: a bullet with no colon outside a link (`Amanda to respond to [the thread](https://...)`) names no one, so the word stays and `brief check` asks for `Name: what they owe`, but short prose before a colon still reads as a name. `review`, the word it replaced, is still accepted and read as `outside`.

`[[brief.statuses]]` entries in the config change these or add words, each with its colors, glyph, rank and description (see [config](config.md#brief-statuses)); `done` is built in.

With none of these, the lemon's own state is shown. `lemonaid brief new` and child
briefs start without a `Status:` line.

## What lemonaid derives

A lemon stuck on a permission prompt or a question for you is placed and drawn
`blocked`, whatever its brief says and with no brief at all. It stops counting
once its transcript moves past the prompt or its next notification arrives;
reading its row doesn't answer the prompt, so that alone doesn't.

A brief without a manual status is shown as one of:

| Shown | When |
|---|---|
| `active` | the lemon is mid-turn |
| `idle` | the lemon is between turns and will read a message sent to it |
| `deaf` | a lemon is between turns with no mailbox waiter armed, Claude Code moved its conversation to a background job, or Codex has held its messages for a minute on an idle Codex thread |
| `dead` | no harness is running on the terminal the lemon last reported from |

The inbox confirms a missing harness with the same recipient check used by
`lemonaid tell` and `lemonaid lemon doctor`. A missing or moved watched document,
an unarmed waiter, or a stale recorded tmux window does not make a lemon `dead`.
For cmux sessions, the check follows the current session rather than its old tty.

These come from the facts `lemonaid tell` already uses to say whether a message will
be read (`docs/messages.md`). An idle Codex lemon needs its mailbox waiter armed to
start a turn from queued messages.
A Claude lemon listens while its mailbox waiter holds the lock, and its Stop hook
refuses to end a turn without one. So a held lock means the lemon is reachable,
not that it waits on anything in particular: what it waits on is the `### Waiting
on` part of `## Now`, which an `idle` card shows. Harnesses lemonaid can't probe
(OpenCode, OpenClaw) show `active` or `idle` only.

A Claude lemon is briefly deaf each time its mailbox waiter hands it a message,
until it rearms one, so the inbox marks `deaf` only after 15 seconds of it. A
lemon whose conversation is parked in a background job, or whose messages Codex has
held for a minute, is marked `deaf` at once, even while its scout still holds its mailbox
lock.

A lemon marked `deaf` (never a `done` one, see below) is never hidden in the inbox: not by `fold_statuses`, a collapsed
group, a search, a quiet reviewer's filter, or an arranger's fold. The 15 seconds
before it is marked are not covered. Snoozed and archived lemons are out of the
inbox by the user's own choice and stay so. A collapsed group's header is still
colored by its most pressing status other than `done`, which for a deaf lemon is an
ordinary one.

`dead` and `deaf` are also marked on a card with a manual status other than `done`,
since a `blocked` lemon that has exited will not see the answer.

## Older briefs

`Status: working` and `Status: waiting` are read as no status. `brief check` accepts
them, so an older brief does not stop a Claude lemon's turn from ending.

`lemonaid brief status --self clear` removes the `Status:` line. `working` and
`waiting` do the same, and say so, so instructions written before this change still
work.

## Where the inbox puts it

A brief with no manual status sits with the ordinary unread and read rows, as
`working` and `waiting` did. For `fold_statuses` it counts as what it shows, so
folding `idle` keeps an `active` lemon in the list, as `working` once did, and a
lemon that stops listening comes out as `deaf` or `dead`. In `fold_statuses`,
`waiting` means `idle` and `working` means `active`.

## Watching children

`lemonaid watch briefs --to` takes only manual statuses. A child that clears its
status is recorded as having none, so returning later to the same status counts as
a new entry.
