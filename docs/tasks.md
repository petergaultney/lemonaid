# Tasks

A task records who must act next on one piece of unfinished work. It has a stable ID (`task:<uuid>`), a one-line description, one holder at a time, and an append-only event history. The brief still specifies the work; the task only says who holds it.

Task support is off until you set `[tasks] enabled = true` (see [config](config.md#tasks)).

## Creating tasks with briefs

With tasks enabled, `brief new` gives the new brief exactly one task disposition before it reports success. That covers both an unattached `--child` brief and one attached to a running lemon with `--self`, `--session`, `--channel` or `--id`:

| Options | Result |
|---|---|
| none, or `--new-task` | A new task held by the new brief, sponsored by its parent. |
| `--task TASK_ID` | The new brief becomes the existing task's holder. Use this for a reviewer once you're ready to wait on it. Anyone can take a task: if the caller didn't hold it, the former holder gets a message saying who has it now. It's refused if the task changed hands after the command checked it. |
| `--task TASK_ID --observe` | The brief is linked to the task without taking it, and the command says the holder hasn't changed. |
| `--no-task REASON` | A standing role (coordination, monitoring, on call) records why it has no task. |
| `--task-url URL` | With a new task: its subject URL. A review template's new task takes its `--pr`. |

A template listed in `[tasks] existing_task_templates`, `review` by default, takes the work's existing task: it refuses to run without `--task TASK_ID` (add `--observe` to follow the task without taking it). A review is a turn on the work, so the reviewer hands the task back to the author when it is done. `--new-task` is accepted only when no open task has the brief's `--pr` as its URL, as for a teammate's PR that no lemon's task covers; the reviewer then holds that task, with Status `outside` while it waits for the author's changes and `approve` once it recommends approval. With `--author LEMON`, the PR is a lemon's, so the reviewer never sets `approve`: it hands the task to that author when its verdict is written and sets no status. Remove `review` from the list to let a review hold a task of its own regardless.

A new child task blocks the parent's own task when the parent holds exactly one; it then counts as the parent waiting for the child. If the parent holds several, choose one with `--for-task TASK_ID`, or say the work blocks none of them with `--independent`. A cycle of tasks waiting on each other is refused.

The JSON output adds `disposition`, and `task_id` or `reason`. A taken task adds `taken_from`, and an observer link or a taken task adds `notice`, the line also printed on stderr. If the brief file was written but its task wasn't recorded, the command fails with the brief's path and the exact `lemonaid brief task ensure <brief> <options>` command that records the same disposition: the same exemption, task, or parent task. `ensure` takes the same task options. When the brief already has a disposition, it reports that one, and refuses options that contradict it. A brief attached to a running lemon has started at once (one waiting in a window starts when its lemon does), and blocks none of the caller's tasks unless `--for-task` says so. A child brief is linked to its parent at once, so the parent's tree listing shows the task before the child's lemon starts.

## Holding

**Waiting on a lemon is a task; waiting on a person or a process is a Status.** A task's holder is always a lemon, `brief:<Lemon-ID>`, and records which lemon moves next. A lemon waiting on another lemon hands it the task, or waits for that lemon's own task with `task depend`. A lemon waiting on a person or a process keeps its task and sets its brief's Status (`blocked` or `merge` for the user, `outside` for a teammate, `running` for a process), which covers every task it holds. `lemonaid task show TASK_ID` names the holder, so you can message it yourself. The previous holder is kept as the fallback contact. Assigning a task makes the receiver its holder immediately:

```bash
lemonaid task assign TASK_ID --to BRIEF --reason TEXT
```

The receiver must be live: a lemon attached to its brief whose harness runs. A dead, archived or unstarted lemon is refused, with the command to resume it. The holder hands a task on this way once it is no longer the one to move next. Anyone else who runs it takes the task, and lemonaid messages the former holder. The new holder, other than the caller, is messaged too. `task create`, `brief new` and `brief task ensure` do the same for a running brief that isn't the caller. A repeated `--request-id` sends no message again.

A brief that hands a task on, by `task assign`, by going done, or by having it taken, observes it from then on; `lemonaid task unobserve TASK_ID` stops that. To follow a task another brief holds, run `lemonaid task observe TASK_ID`. When your own task duplicates it, `--instead-of OWN_TASK_ID` also closes yours as a duplicate, in the same transaction.

An open task always has a holder that can move. Archiving a brief (by hand, by the idle sweep, or when its place is tossed) first hands each open task it holds to the nearest live lemon from its parent up, or else to the task's previous holder or sponsor while live, and refuses when no live lemon is left. When a holder that has started with its task is no longer live, the inspector tells whoever assigned the task, or failing that the nearest live lemon above them, and then above the holder, up to the root, to resume the holder or hand the task to a live lemon.

When a brief's lemon first starts, the session's launch context lists its open tasks and records the start; until then, the default checker gives the task's creator a launch grace before challenging it. Resuming the session does neither again. There is no separate acceptance step: a holder that idles with a task is challenged by the idle rule.

## Waiting for another task

```bash
lemonaid task depend TASK_ID --on OTHER_TASK_ID
```

A task can wait for another lemon's task: its holder isn't idle while that task moves, and when it closes, the holder is told to pick up its result. A cycle is refused. `brief new --for-task` records the same wait for a child's task.

## Waiting for a set time

```bash
lemonaid task wait-until TASK_ID TIME --reason TEXT
```

A holder waiting for a launch window or a cooldown says so, and the inspector doesn't challenge it as idle until then. `TIME` is a duration from now (`45m`, `2h`) or an ISO time, local unless it has an offset; a time already past is refused. A later `wait-until` on the task replaces the earlier one, and a task handed to another lemon starts without it. After `TIME` the idle rule applies again, with no new grace. A lemon still arms its own wake-up for `TIME`, such as `lemonaid run --self -- sleep 3600`; this command only tells the inspector why it is idle. Set no Status for it, since `running` means a process you mind.

I chose a task verb over counting a `lemonaid run` command as a wait. A command has no end time the inspector can trust, so a hung one would hide an idle lemon indefinitely, and a lemon would also be excused for every command it ever started.

## Results, closing and done

```bash
lemonaid task result TASK_ID --evidence REF   # a commit, PR, document or brief; the task stays open
lemonaid task close TASK_ID --reason TEXT
lemonaid task reopen TASK_ID --reason TEXT    # back to its last holder
```

A lemon closes a task once its work is finished, even while its brief goes on with other work. `--reason` says where the result is; when the result is a PR, set it as the task's URL first, so the inspector can check it (see below). Closing a task releases every task that waited for it, and lemonaid messages each waiting task's holder to pick up the result. Anyone may close or reopen a task, and if it isn't the caller's, its holder is told.

With tasks enabled, `brief status done` hands each open task the brief holds to its parent, or the nearest live lemon above it when the parent isn't live, and puts it in the `check` state, with the reason "says this is done; check the work". A task's lifecycle is `open`, `check` or `closed`; a task in `check` is still inspected, so a parent that sits on it is challenged, and handing it on returns it to `open`. The parent gets a message saying how to close the task or hand it back. `done` is refused while the brief holds an open task and has no parent, or no live lemon above it; the refusal lists each task with the commands to close it or hand it on.

## Commands

```bash
lemonaid task list --holder self --json          # tasks you hold
lemonaid task list --tree self --json            # tasks your lemon tree holds or specifies
lemonaid task show TASK_ID --json                # state, linked briefs, dependencies, events
lemonaid task create --brief BRIEF --assign BRIEF --description TEXT [--url URL]
lemonaid task assign TASK_ID --to BRIEF --reason TEXT
lemonaid task observe TASK_ID [--instead-of OWN_TASK_ID]
lemonaid task unobserve TASK_ID
lemonaid task depend TASK_ID --on OTHER_TASK_ID  # it waits for that task
lemonaid task result|close|reopen TASK_ID ...
lemonaid task inspect [--dry-run]                  # run one inspector pass now
lemonaid task recheck --all | BRIEF...             # ask the checker to have lemons re-check their Status
lemonaid task set-url TASK_ID URL --reason TEXT  # a successor PR keeps the task's ID
lemonaid task export                             # every task with its events, as JSON
lemonaid brief task ensure BRIEF
```

A task's URL is its subject: usually a PR or a document, set once the work becomes one. An absolute file path is stored as its `file://` URL. Its subject and its holder's brief are usually kept together, so lemonaid hints, and never refuses, in both directions. Setting a task's PR or file URL (`task create --url`, `task set-url`) prints the `brief pr add` or `brief doc add` command when the holder's brief doesn't list it under PRs or Docs. Adding a PR or document to a brief (`brief pr add`, `brief doc add`) prints the `task set-url` command for each task the brief holds with no URL, unless one of its tasks already has that URL. A hint goes to stderr, or to `hint` or `notice` in `--json`.

`--tree` follows parent links (see [lineage](lineage.md)), not task dependencies. Each task appears once, with every tree brief it connects to as `holder` or `spec`. Closed tasks need `--include-closed`.

Every change is conditional on the task's revision. A command reads the current revision once; `--expect-revision N` pins it instead. A conflict reports the current holder and revision and changes nothing. `--request-id` makes a command safe to repeat: a request that already committed returns its first result, and reusing an ID for a different change is refused.

## Replaying a checker offline

A checker is an external program that decides whether a task's holder is progressing, waiting legitimately, or needs a challenge. `lemonaid task replay CORPUS.json` runs one over saved snapshots, without a database, and lists every verdict that differs from the snapshot's `expected` value or from `--baseline`; it exits 1 if any do. Without `--checker`, it runs the default checker in `lemonaid.tasks.checker.default`.

The checker reads and writes a tab-separated line protocol, version 1. Each file starts with `protocol<TAB>1`, and `%`, tab, CR and LF in fields are written `%25`, `%09`, `%0D` and `%0A`. In the default checker, an idle holder isn't challenged while its brief has a Status other than `done`, since every status says it waits on a person or a process. A Status covers every task the brief holds. A Status that the task's PR contradicts is challenged instead, even while CI runs or a dependency waits: `done` while the PR is open, or `merge` while the PR is a draft, its CI failed, or it is merged or closed. On a PR the user's own GitHub account opened, `merge` is also challenged while a person assigned to it hasn't approved it (set `outside`), and `outside` once a person has approved, every assignee has approved, and nobody's latest review requests changes (set `merge`); review requests and the author's own assignment don't count, and a review of a teammate's PR isn't judged this way. A task in `check` whose PR is still open is put to the parent checking it (as `check-claim`), to hand back to the lemon that said it was done. Needs or Waiting on text never stands in for a status, and no status waits on a lemon: that is a task handed on, or a dependency. A dependency counts as a wait only while the child task's own latest finding is `ok` or `wait`; a closed dependency is the holder's move once the idle grace has passed since it closed. A time declared with `task wait-until` is a wait until then. CI known to be running on the task's PR is a wait; in any other state, or with no PR on the task, an idle holder is challenged under the idle rule. An idle holder's grace starts no earlier than its assignment, or its lemon's start with the task, and a lemon taking a turn isn't inspected at all. An evaluate input has `context`, `case` and `fact` records and one subject: a `task`, or a `brief` (`brief<TAB>LEMON_ID<TAB>parent<TAB>PARENT_ID`, where the parent is its nearest ancestor that has a task disposition) for a working brief that has no task; a fact's availability is `known`, `unknown` or `unavailable`, and an unknown fact never supports a verdict. The output is the complete finding set for that one subject, naming it by its task ID or Lemon-ID: `ok`, `wait`, `unknown`, `challenge`, `adjudicate` and `recheck` records. Output naming another task, or mixing `ok` with a challenge, is reported as a checker failure.

## Facts and the default rules

A checker sees only the facts it declares it watches. Beyond a PR's `state`, `draft`, `checks` and `head`, and its assignees and approvals, lemonaid observes:

- `pr URL mergeable`: `MERGEABLE`, `CONFLICTING`, or `UNKNOWN` while GitHub computes it.
- `pr URL unresolved`: one line per unresolved review thread, saying who spoke last in it: `user` or `other` (whether the user's own account wrote the comment), the GitHub login, and the lemon name signing it, if it is signed (`StateJob` for `🍋 StateJob (Reviewer): ...`). Lemons comment through the user's account, so only a signature tells a lemon's comment from the user's.
- `pr URL user_verdict`: the state of the user's own account's latest review on the PR, or empty for none.
- `brief ID signing_names`: every name the brief's lemon has signed comments with, current first, space-separated. A rerolled Brief-ID adds a name.
- `brief ID status_since` and `brief ID needs_since`: when lemonaid first saw the current Status and the current `Needs` text, from the brief's modification time when it saw them.
- `brief ID needs_links`: each local file the brief's `Needs` links to, one per line, as `PATH` or `PATH#HEADING`. An `obsidian://` link resolves through `[brief] vaults`; a web link is left out.
- `brief ID owned_prs`: each PR the brief owns, one URL per line: one an open task it specified names, or one its brief watches as the PR's author, the role `watch --self --status` reports. A PR it watches as a parent or because its brief links to it isn't its own, and holding a task doesn't make its PR the holder's, so a task an author hands its parent stays the author's. A PR the scout host's snapshot shows merged or closed is left out; one with no snapshot stays in.
- `brief ID others_prs`: one line per PR the scout host's snapshot shows open that the brief doesn't own, on a task it holds or observes or that one of its children specified: the URL, then its owners' Lemon-IDs, space-separated.
- `brief ID held` and `brief ID held_checking`: the IDs of the open tasks the brief holds, and those of them awaiting its completion check.
- For each file in `needs_links`, and for any watched `file`: `exists` (`true` or `false`), `modified_at`, `headings` (its Markdown headings, one per line, Relay comments removed), `sha256`, and `captured`.

The default checker builds these rules on them, each a `status-claim` challenge to the holder once it has idled past its grace:

- `merge` while the PR conflicts with its base, or while an unresolved review thread's last word is someone else's: signed by another lemon, or unsigned from another account. An unsigned comment from the user's own account could be the holder's or the user's, so it never counts.
- `approve` once the user's own latest review approved the PR.
- `merge` on a brief that owns no open PR while another lemon's PR is known from `others_prs`, such as a parent whose children's PRs are ready. The message names each PR and its owners, and goes out on the first task the brief holds that isn't awaiting its completion check, so the brief gets one. A brief that owns any open PR isn't judged by this rule.
- `blocked` or `alert` with no `Needs`, or with a `Needs` link to a file that doesn't exist or a heading that file doesn't have. A file edited within `policy.file_quiet` (60 seconds) isn't judged yet, and the rule never reads what a linked section says.

### Composing a checker from the default rules

The default checker is a rule set, `lemonaid.tasks.checker.default.rules.DEFAULT`, whose rules sit in stages: `absent` (the holder can't move), `claims` (a Status its facts contradict), `waits` (a dependency or running CI), `declared` (a wait the Status declares), `idle` (the last resort), plus `closed`, `uncovered` and `watches`. Within a stage the first rule that returns findings decides it. The `asks` stage is the exception: every rule in it runs, and its findings are added to the others, as the default re-checks are. A claim stops waits from excusing the holder, and is held until the idle grace passes. `lemonaid.tasks.checker.default.compose` documents the order.

A checker of your own can reuse the default rules and add its own by replacing a stage:

```python
from lemonaid.tasks.checker.default import rules

MINE = rules.DEFAULT._replace(claims=(my_blocked_rule, *rules.DEFAULT.claims))

if __name__ == "__main__":
    rules.main(rules=MINE)
```

A rule takes the input's view, the policy (`settings.read(view.context)`) and the holder's Lemon-ID, and returns protocol records, or [] to pass. Rules about your own conventions belong here, with their text in `[tasks.policy]` if you like, rather than in lemonaid's defaults.

## The inspector

With `[tasks] inspect_interval` above 0, the scout host runs a pass every that many seconds while it runs, which is while any lemon does. `lemonaid task inspect` runs one pass now. Only one pass runs at a time; a second one started meanwhile is skipped. Each pass evaluates every open task with the configured checker (`[tasks] checker`, or the default checker). It first asks the checker to `describe` what it watches: `task`, `lemon`, `lineage`, `pr`, `brief` or `file` keys. A `lineage` key gives a lemon and its ancestors, nearest first, and whether each is live. Then it hands `evaluate` facts for exactly those watches, the task's open cases, and what only lemonaid knows: when a task it waited for was closed, who made the current assignment, and any dependency cycle through it. A file is captured by content under the state directory's `task-captures/`, and its fact names that copy. A watch of any other kind is reported as a checker failure.

The scout host keeps one checker process running, started as `CHECKER serve`, and `task inspect` starts one for its pass. Each request is `request<TAB>ID<TAB>OPERATION` (`describe` or `evaluate`), the input as a file would hold it, and `end<TAB>ID`; the checker answers with `response<TAB>ID`, its output and `end<TAB>ID`, or one `failed<TAB>ID<TAB>REASON` line, in any order. A checker that exits or misses `checker_timeout` is started again, and its unanswered requests count as checker failures. The scout host remembers each subject's input, leaving out the pass's time and when each fact was observed, and asks the checker again only when that input changes or the earliest `recheck` or `wait` time in its findings comes, so a pass in which nothing changed asks nothing. PR facts come only from the scout host's snapshots of PRs a lemon watches: a PR becomes evidence once a lemon names it in its brief, and the inspector makes no GitHub calls of its own.

A complete finding set replaces the task's open cases. A challenge it repeats stays open and isn't sent again, and one it leaves out is resolved. A checker failure, a timeout or an `unknown` finding leaves every case as it was. A case is about one assignment and subject URL, so closing, reassigning or re-pointing the task resolves it regardless, and so do reopening or closing it. A finding for a revision the task has moved past, or from a pass older than the task's latest evaluation, is dropped.

Each pass also judges every task closed since its last evaluation, until it reaches a verdict; a closing still inconclusive a day later, such as one whose PR no lemon watches, is left. In the default checker, a task whose URL is a GitHub PR shouldn't close while the PR is still open: if the scout host's snapshot shows it open, whoever closed the task, or the nearest live lemon above it, is challenged once to reopen the task, point it at the PR that carried the work, or close the PR. The task is judged each pass until that case resolves. A task closed by a person, with any other URL or none, or while another task not yet closed has the same URL (a review task closed beside the PR's own), is accepted.

The same pass checks coverage. A working brief (not done, archived or dead) that has been idle longer than `policy.coverage_grace` (600 seconds), with no task, exemption or observed task, gets a missing-task case.

The inspector messages each challenge to the brief it names, so every lemon with a task is covered without configuration. Each challenge is sent once per set of facts, no sooner than `[tasks] challenge_interval` seconds after its case opened, so the lemon's own watches report first. A message the lemon received is never sent again: a lemon that read it and judged it wrong isn't asked again until the facts change, which opens a new case with its own message. A message still waiting in the mailbox, because the lemon was dead or deaf, is replaced by a fresh copy every `[tasks] challenge_interval` seconds, so the mailbox never holds two. The inspector tells the two apart by the message's read receipt (`lemonaid mailbox receipt`), found from a key hashed from the case's facts, so a case that resolves and opens again on the same facts, as when its holder takes an unrelated turn, finds the message already sent. A brief listed in `[tasks.opt_out]`, with its reason, gets none. `--dry-run`, or `challenge_interval = 0`, lists what a pass would send instead of sending it; the cases are still recorded. Lemonaid finds each working brief with no task, exemption or observed task, and hands it to the checker as a `brief` subject, the same way as a task; a brief that has one is covered without asking. The default checker challenges such a brief once it has idled past `policy.coverage_grace` (600 seconds), telling it to ask its parent to define a task, and the parent to ask the human if it isn't sure; a brief with no parent is told to run `brief task ensure`. A message is the checker's reason under a one-line header, so a custom checker writes every word a lemon reads. Adjudications, and challenges for anyone other than a brief, are listed, not sent. Each case is checked again just before it is sent, so one made stale since its evaluation sends nothing. What a lemon reads with its own tools is a fact; when lemonaid can't see something, the fact is `unknown` and the checker makes no accusation on it. Whether a lemon is still running is unknown when lemonaid has no recorded terminal for it. The inspector reads only the receipts of the messages it sent, never the messages in a lemon's mailbox.

### Contested statuses

While an open challenge with the obligation `status-claim` disputes a brief's Status, the inbox card strikes through its status word and adds a `contested:` line with the challenge's text, the brief popup says **Status contested** with the same text, and the grove tags the lemon `merge?` (its status with a question mark). The brief still says what its lemon wrote; lemonaid never changes a Status. The mark goes when the case resolves: the lemon changes its Status, or the facts change. A custom checker marks a Status contested the same way, by naming that obligation. The default checker's challenge to a parent checking another lemon's `done` uses `check-claim`, since the parent's own Status isn't in question.

### Re-checks

`lemonaid task recheck --all`, or `recheck BRIEF...`, records a re-check request on each open task those briefs hold, for you or an HQ lemon to run when you want lemons to look at their Status again. lemonaid sends nothing itself: the request reaches the checker as the task fields `recheck.requested_at` and `recheck.event`, and the checker decides whom to ask and what to say. The default checker asks an idle lemon holding a Status, once per request, until it takes a turn.

The default checker also asks for a re-check when a file a brief's Needs links to changed after its Status and Needs were last set, and the lemon then took a turn that left both as they were. It reads the brief facts `status_since`, `needs_since` and `needs_links` and each linked file's `modified_at`; when any of them is unknown, it asks nothing. Both re-checks use the obligation `status-recheck` and end with `policy.recheck_text`, so your conventions for how a lemon should answer go in your config, not in lemonaid.

