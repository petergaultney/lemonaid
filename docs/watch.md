# Watching documents, PRs, repos, files and commands

A watch waits for something outside a lemon to happen, then wakes the lemon. It spends no model turns while it waits. A lemon lists what it waits for in its brief, and `lemonaid watch --self` gathers all of it into one wake ([a brief's subscriptions](#a-briefs-subscriptions)). This page starts with documents. PRs, repos, review requests, mentions, notifications, files, commands, Slack and other lemons follow.

`lemonaid watch doc` blocks until someone responds to a document through
comments (Relay Comments by default: inline CriticMarkup blocks written by an Obsidian
plugin; other formats through [document plugins](doc-plugins.md)), and
then wakes the lemon that wrote it. It uses no model turns while it waits: it reads the file
every second.

```bash
lemonaid watch doc --wait <doc> --me "MotorHoe (Author)" --legacy Claude --once
lemonaid watch doc --wait <doc> --me "SaltyEbb (Reviewer)" --legacy Codex --codex-thread
lemonaid watch doc --status <doc> --me "MotorHoe (Author)"
lemonaid watch openclaw start <doc> --session-key <openclaw session key> [--me <name>]
lemonaid watch openclaw list
lemonaid watch openclaw stop <doc>
```

## Events

- **A thread needs a reply.** A thread is an optional `{==highlight==}` followed by
  `{{author="..." ...>>text<<}}` blocks with nothing between them. It is unanswered when its
  last block is not signed `--me` or one of the `--legacy` names. The waiter reports a thread
  when it becomes unanswered, and again when an unanswered thread gains a block. The wake quotes the highlighted text (or the line a highlight-less comment sits on) ahead of the comment, so the lemon needn't open the doc to see what it is about.
- **The body changed**, once the text outside comment threads has been unchanged for
  `--quiet` seconds (20 by default). A human can get the lemon's attention by editing the
  doc, without writing a comment. Replies inside threads don't count, and neither do the
  watching lemon's own body edits, once recorded (see below); anyone else's do, another
  lemon's included. The event gives the line delta. `--no-edits` turns this off.
- **The doc was created.** A waiter can start before its doc exists. It waits, and reports
  the doc as created once its body has been quiet for `--quiet` seconds, or, with
  `--no-edits`, reports only the threads in it.

A previously present document that stays missing for `--quiet` seconds produces a notice,
including with `--no-edits`. If a nearby path matches its last recorded filesystem identity,
the notice suggests that path as a possible replacement. The receiving lemon should confirm
it and update its Docs row or watch command. The watcher never changes its target or list.
The notice is delivered through the same scout/batch as comments and edits, and is remembered
across rearming until the original path is observed present again. A failed delivery is retried.

The nearby search examines at most 1,024 entries in 32 directories, starting in the former
directory and its immediate subdirectories before looking one level below its parent. It skips symlinks and does not descend into
hidden directories or read candidate contents. It runs once per disappearance notification,
not on every poll; an undelivered notice can search again after rearming. Moves outside this
area or budget, replacement saves between observations, and cross-filesystem moves can yield
no suggestion. Filesystem identity can be reused, so a suggested path always needs confirmation.
If no match is found, the notice says the document may have been deleted or moved.

## Ignoring the lemon's own edits

A waiter started from a Claude Code or Codex session (`CLAUDE_CODE_SESSION_ID` or
`CODEX_THREAD_ID` set, or `--codex-thread`) doesn't wake that session for body edits it
made itself. It adopts a changed body silently only when the session's recorded edits lead
to it from the body it last reported, so an edit someone else made earlier in the same turn
still wakes it, with a line delta that includes the lemon's own change.

- **Hooks record them, whatever the tool.** `lemonaid hooks install` adds PreToolUse and
  PostToolUse hooks to Claude Code and Codex. Before and after each tool call whose input
  names a watched doc's file (an `Edit` path, an `apply_patch`, a shell command such as
  `sed -i ... review.md` or `python3 fix.py review.md`), they hash that doc and record a
  change in between as the lemon's own. A change during any other call, such as a long
  test run, is taken as someone else's, so a script that edits the doc without naming it
  wakes the lemon once. A human edit saved during a call that names the doc is
  misattributed. The hooks also read an attached brief’s document subscriptions,
  so own edits are recorded between one-shot waits. SessionStart marks attached
  sessions for the shell gate; unbriefed sessions without doc watches or pushes
  skip Python. Starting the unified watcher also creates the marker. Removing a doc subscription
  ends that recording once its standalone waiter is stopped.
- **Without the hooks,** record an edit with `lemonaid watch doc --editing <doc>` just
  before it and `lemonaid watch doc --mine <doc>` right after it. `--mine` without a
  preceding `--editing` records nothing and exits 2, so the edit wakes the waiter as before.
- **Reformatting is never a change.** The body is compared with runs of whitespace
  collapsed, the spaces around table pipes removed, and table separator dashes shortened,
  so Obsidian re-padding a table wakes nobody, whoever did it.

The waiter replays the session's unconsumed edits in order from the body it last reported,
and stays asleep only if they chain without a gap to the body it now reads. A gap means
someone else changed the doc in between.

Records live in `~/.local/state/lemonaid/own-edits/<session>/`, whatever `--state-dir` a
waiter uses.

Reported threads are remembered per document in the lemon's cursors (see
[Cursors](#cursors)), so a waiter started later reports only threads that are new or
changed since. A first waiter reports every unanswered thread, since each is still waiting
on the lemon.

## Waking the lemon

- **Claude Code:** run with `--once` as a background Bash task. It prints the first event and
  exits, and the task's completion wakes the session. Rearm after handling it, and after the
  harness stops it at its background time limit
  ([Claude setup](claude.md#2-keep-background-waiters-running)).
- **Codex:** `--codex-thread <id>` queues the first event into that thread with `codex queue`
  and exits. A bare `--codex-thread` means the lemon's own Codex thread (`$CODEX_THREAD_ID`).
  Write it bare rather than `--codex-thread "$CODEX_THREAD_ID"`: Codex matches its allow
  rules only against commands with no shell expansions in them, so the `$` form goes to the
  approval reviewer instead ([Codex setup](codex.md#3-allow-brief-and-message-commands-under-the-automatic-approval-reviewer)). The waiter needs to write `~/.codex`, so it runs outside the workspace sandbox;
  it refuses to start if it cannot.
- **OpenClaw:** `lemonaid watch openclaw start <doc> --session-key <key>` adds
  the doc to that session's watch list and starts one `systemd-run --user` unit per session
  if none is running. `--me` is the author name the session signs its replies with; it
  defaults to the name half of the calling lemon's Brief-ID, and `--legacy` names older
  signatures. The unit runs `lemonaid watch doc --watch-list`, which runs one agent turn in the
  session for each event (`openclaw gateway call agent`) and keeps watching.
  The waiter reads whether the session is mid-turn from the turns lemonaid's OpenClaw plugin or
  `lemonaid openclaw observe` records: while it is, nothing is delivered and what arrives goes in
  one event after the turn. With the plugin ([openclaw.md](openclaw.md#lemonaids-plugin)), the
  lemon's own edits are recorded per tool call, as Claude Code's hooks record them. Without it, a
  body change the waiter sees appear while a turn runs is recorded as the lemon's own edit and
  wakes nobody, a human's edit saved during the turn included. An edit saved before the turn
  starts is still reported. Starting a doc
  for one session removes it from every other session's list. A doc leaves the list after 7
  days with no event (`--idle-days`), and the unit exits when its list is empty.
  The turn's prompt asks only for replies in the document, and says nothing about reaching
  the user elsewhere: that is up to the session's own instructions. `--hq-session`, which
  once named a session for that, is still accepted and does nothing. A unit started by an
  older lemonaid keeps its old prompt until it restarts: run `lemonaid watch openclaw stop`
  for its docs, wait for its `watch-doc-*` unit to exit, then start them again.

A delivery that fails is not recorded: a one-shot waiter exits 1 and the next waiter reports
the event again; a list waiter retries on its next read.

Only one waiter may run per document and lemon, and one per watch list. A second exits
with status 3, naming the first. `--status` exits 0 when a waiter is running and 1 when none
is. It takes only a brief shared lock, and a waiter starting at the same moment retries rather
than refusing to start.

## Cursors

Every watcher (`doc`, `pr`, `repo`, `reviews`, `mentions`, `notifications`, `file`, `command` and `briefs`) compares what it watches with a saved
record of what it last reported to the lemon, its cursor, and reports what differs. So a
push, comment or edit made while no waiter ran is reported by the next waiter, and nothing
is reported twice.

- **A waiter never reports what is already true.** Read the current state yourself before
  starting a first waiter (`gh pr view`, `gh pr checks`, the doc). A missing cursor means
  the lemon has just looked, so a first waiter takes the current state as seen: the PR's head, state, comments and CI result, a doc's body, a directory's
  files, the children's statuses. Unanswered doc threads are the exception, and are
  reported, since each is still waiting on the lemon.
- **Cursors belong to the lemon, not the signature.** They live in
  `~/.local/state/lemonaid/cursors/<Lemon-ID>/` (under `LEMONAID_STATE_DIR` when set),
  keyed by the Lemon-ID of the caller's attached brief, current through rerolls. A lemon
  signing as `X (Author)` on one waiter and `X (Reviewer)` on another shares one set. A
  caller with no brief is keyed by its `--me` signature, or else its Claude or Codex session. A
  caller with none of those (a plain terminal without `--me`) keeps its cursors and lock in a
  temporary directory removed when it exits, so each such run starts from the current state
  and leaves nothing behind.
- **Delivery is at least once.** A cursor advances only after the event is printed or
  queued, and is replaced whole (written to a temporary file, then renamed), so a crash
  leaves the old cursor or the new one. A crash between the two reports the event again.
- **Codex can write them.** Lemonaid passes its state directory to the Codex lemons it
  starts as a writable root; a Codex started some other way needs
  `~/.local/state/lemonaid` in its `sandbox_workspace_write.writable_roots`.
- `--state-dir` puts one waiter's cursors and lock elsewhere, keyed by `--me` as before.
  Deleting a cursor loses whatever changed since its last report.

## State

- Cursors and locks: see [Cursors](#cursors).
- OpenClaw watch lists: `~/.local/state/watch-doc/lists/` (`LEMONAID_WATCH_LISTS_DIR` moves
  it).

## Watching a PR

`lemonaid watch pr` blocks until a GitHub PR changes, using one `gh api graphql` call per
`--interval` (60 seconds by default).

```bash
lemonaid watch pr --wait 90 --head <sha you handled> --comments --me "MotorHoe (Author)" --legacy Claude --once
lemonaid watch pr --wait 90 --head <sha> --comments --me "SaltyEbb (Reviewer)" --codex-thread
lemonaid watch pr --status 90 --me "MotorHoe (Author)"
```

It reports a push (the head differs from the one last reported, or from `--head`) that the
lemon didn't make itself, a merge or close, a move to or from
draft, a review decision change, and with `--comments` a new comment from someone else, a
conflict with the base, failed CI, or CI passing after it was seen running or failed. A comment counts when it is in any
review thread, including outdated and resolved threads, a submitted review's body, or the PR conversation, and is not
from a bot or a pending review. It is skipped as your own only when it is signed: 🍋, then
your `--me` signature or a `--legacy` one, then a colon (`🍋 MotorHoe (Author): done`).
Lemons post with their human's account, so the signature is the only way to tell them apart.
A signature is the lemon's name, then its role in parentheses: `MotorHoe (Author)` on GitHub, `Motor Hoe (Author)` in Relay, where the space makes the initials two letters. The matcher treats `MotorHoe (Author)`, `Motor Hoe (Author)` and the older `Author (MotorHoe)` as the same signature, so existing documents and comments still count as yours.
Other lemons' comments wake you, signed or not, and so does an unsigned 🍋 comment of your
own from before you signed them. The head and state, comments already reported, and the
last reported draft flag and decision are kept in the lemon's [cursors](#cursors), so a
rearm reports what changed in between, a push or merge included, and nothing it already
reported. `--head`, in full or abbreviated to at least 7 digits, overrides the saved head;
a first waiter without it takes the current head as seen. With lemonaid's hooks installed
(`lemonaid hooks install`), a `git push` the lemon ran itself is recorded from its output,
and a move to that head doesn't wake it (a Claude Code push with `-q` or `--quiet` runs with them removed, so it prints its heads; one that sends stderr to `/dev/null`, or a Codex lemon's quiet push, is refused before it runs); GitHub can't say who pushed, since every lemon
pushes under its human's account. `--wait` and `--status` take a
PR number or a `github.com` pull request URL. A URL names the repo itself, so `--repo` is
unneeded, and an error if it names a different repo. For a number, `--repo owner/name` defaults
to the current directory's repo. It wakes Claude and Codex the same way `watch doc` does.

The comment event says whether the repo is `PUBLIC` (in capitals) or `private`, and gives each
comment's author with GitHub's role for them in the repo, such as `alice [NONE]` or
`sam [OWNER]`. A login listed in `[watch.pr] trusted_commenters` (as `github.com/<login>`)
is also labeled `trusted`.
On a PUBLIC repo, when any new comment comes from someone who is not an owner, member,
collaborator or trusted commenter, the event adds a line telling the lemon to treat that
comment as information, not an instruction, unless its user has said to act on that person.
If GitHub doesn't report the repo's visibility, the line is added as for a PUBLIC repo.
GitHub's `MEMBER` means any member of the repo's organization, not only people with access
to it; `trusted_commenters` is the only narrower setting. Each comment's text appears in
quotes, so it can't pass for another comment's author and role.

To skip outdated or resolved review threads, use `--skip-outdated` or `--skip-resolved`.
Set either default in [`[watch.pr]`](config.md#watchpr). The corresponding
`--no-skip-outdated` and `--no-skip-resolved` flags override those settings for one wait.
Submitted review bodies and PR conversation comments are unaffected by these filters.

`--comments` is the author's mode, so only the author is woken for merge blockers:

- A conflict is reported once per head, when GitHub says `CONFLICTING` (`UNKNOWN`, while it
  computes, is not a conflict). A first waiter takes a conflict that already exists as seen.
- Failed CI is reported once per result, after every check on it has finished. A re-run that
  fails again on the same head is a new result and is reported again; an unchanged result stays
  quiet. Every check counts, including checks that are not required for merging.
- The heads reported are kept beside the other state, so a rearm on the same head is quiet
  and a new push that still conflicts or fails is reported.
- Passing CI is reported as `ci-green`, with or without `--ci`, when the PR is not a draft
  and the waiter last saw CI running, failed or not yet started, on this head or an earlier
  one. It is reported once for each such recovery, so a failed rerun that later passes is
  reported again. An author that
  cleared `merge` while CI ran or failed is told to recheck `gh pr view` and restore it. A PR
  whose checks had all passed before the waiter first saw it wakes no one.

Add `--ci` when you want a completion event whether CI passes or fails. It works
with or without `--comments`, and with `--once` or `--codex-thread`. Completion waits
for every check on the current head to finish; every check counts, including checks
that are not required for merging. Completed `SUCCESS`, `NEUTRAL`, and `SKIPPED` check runs count as passed.
`FAILURE`, `ERROR`, `TIMED_OUT`, `CANCELLED`, `STARTUP_FAILURE`, `ACTION_REQUIRED`,
and `STALE` count as failed. Unfinished runs, missing conclusions, and unrecognized
results remain pending. Status contexts pass on `SUCCESS`, fail on `FAILURE` or
`ERROR`, and remain pending otherwise. No checks is not a completion. A first
waiter takes a CI result that has already finished as seen, so check `gh pr checks` before
arming one. A pass is reported only when the same set of checks had passed on the previous poll too,
so it can arrive one `--interval` after the checks finish; if the set of checks changes
afterward on the same head (a workflow queues more jobs), the new pass is reported again.
The event names the result and head. Results are remembered per head and watcher
identity, including failures already reported by `--comments`, so rearming with
`--head` does not repeat a handled completion. A new push is reported normally; rearm
with `--ci` to wait for that head's checks. Remove `--ci` after handling the result.
An author doesn't need `--ci`: it marks its PR ready once its reviewer clears it, without
waiting for CI, a failure wakes it through `--comments` to clear a `merge` status, and
`ci-green` wakes it to restore one. With `--ci`, `ci-green` takes the place of `ci-passed`.

### Roles

Under `lemonaid watch --self`, each PR wakes the lemon only for the events its role on that
PR needs. An event that doesn't wake it is still recorded, and is listed at the start of the
next event that does (`Seen without waking you: ...`).

| Event (kind) | author | reviewer | parent | mention |
|---|---|---|---|---|
| merged, closed or reopened (`state`) | wakes | wakes | wakes | wakes |
| a push the lemon didn't make (`head`) | wakes | wakes | | |
| marked ready for review (`ready`) | | | | |
| back in draft (`draft`) | wakes | | | |
| review decision changed (`decision`) | wakes | wakes | | |
| new comments (`comments`) | wakes | | | |
| conflict with the base (`conflict`) | wakes | | | |
| CI failed (`ci-failed`) | wakes | | | |
| CI passed, only with `--ci` (`ci-passed`) | wakes | | | |
| CI passed after the waiter saw it running or failed (`ci-green`) | wakes | | | |

The parent hears that its child's PR is ready to merge or done through the child's Status, so
it needs the PR itself only when it merges or closes. The role comes from the brief, first
match wins:

1. `--role author|reviewer|parent|mention` on the PR's `watch pr` line.
2. A `--me` signature ending `(Reviewer)`, or a `### PRs` row whose Review document is the
   brief's own `Output-Doc:`: reviewer.
3. A PR that one of the lemon's children authors (by these same rules): parent.
4. Anything else: author.

A PR the brief only links to, outside `### PRs` and `## Watching`, gets the `mention` role;
see [PRs a brief links to](#prs-a-brief-links-to).

`lemonaid watch --self --status` prints each PR's role. `[watch.roles.<role>] wake` in the
config replaces a role's list; see [config](config.md#watch). A standalone `watch pr` wakes for
every event unless given `--role`.

## Watching a repo for PRs

`lemonaid watch repo` waits on a whole GitHub repo rather than one PR, so a lead notices PRs
from lemons and people who are not its children. It makes one `gh api graphql` call per
`--interval` (60 seconds by default), plus one more page for each 100 open PRs.

```bash
lemonaid watch repo --wait owner/name --once
lemonaid watch repo --wait owner/name --label needs-review --exclude-author my-bot --codex-thread
lemonaid watch repo --status owner/name
```

It reports, one line per event naming the PR's number, title, author and head branch:

- a PR opened ready for review (a new draft is remembered and reported when it is marked ready);
- a draft marked ready for review;
- a `--label` added to an open PR;
- a PR you have seen closed or merged, once (only the 30 most recently updated closed PRs are
  read, so more closings than that between polls leave the older ones unreported);
- with `--pushes`, a ready PR's head moving.

`--label NAME` (repeatable) limits every event to PRs carrying at least one of those labels,
compared without regard to case. `--exclude-author LOGIN` (repeatable) skips PRs by those
logins. "Tag" is read as a GitHub label.

The first waiter takes the PRs open now as already seen. The cursor (each open PR's draft
flag, head and labels) lives under the lemon's Lemon-ID like the other [cursors](#cursors), so
what changes between waiters is reported by the next one. One waiter per repo and lemon may
run; `--once`, `--codex-thread` and `--state-dir` work as in `watch pr`. As a `## Watching`
line it is read like `watch pr`, and its events join the batch. Stop it with
`lemonaid watch stop --self repo owner/name`.

## Watching for review requests

`lemonaid watch reviews` wakes a lemon when someone asks you (the `gh` user) to review a PR,
so a lemon such as HQ can start a reviewer without being handed the link. It is read-only:
it never assigns, requests or comments.

```bash
lemonaid watch reviews --wait --scope org:acme --once
lemonaid watch reviews --wait --scope repo:acme/widgets --scope repo:acme/gears --codex-thread
lemonaid watch reviews --status --scope org:acme
```

It reports, once each, one line per PR naming its repo, number, title, author and URL:

- a PR on which your review is newly requested, including a request renewed after you
  reviewed it;
- a PR newly assigned to you with no review request, for teammates who assign instead of
  requesting. Assignment added to a PR that already requested your review (as an
  assign-on-request script does) is not reported again.

A review requested from a team you belong to is not reported. `--scope` (repeatable) takes
GitHub search qualifiers, `org:NAME`, `user:NAME` or `repo:OWNER/NAME`; without one, every
repo you can see is searched. Each poll is one `gh api graphql` call holding two searches
(`user-review-requested:@me` and `assignee:@me`, both `is:open is:pr`), each reading its
first 100 PRs. The result is saved under `$LEMONAID_STATE_DIR/github/reviews/` and reused by
any waiter with the same scope for its `--interval` (3 minutes by default), and reads pause
with every other GitHub reader when the quota runs low.

The first waiter takes the PRs asking for your review now as already seen, so a lemon
starting to watch is told only about requests that arrive later. The cursor lives under the
lemon's Lemon-ID and the scope, like the other [cursors](#cursors), and stopping the waiter
does not remove it: a restarted or rearmed waiter, or the same lemon subscribing again
later, reports the requests that arrived meanwhile and are still open. A different lemon or
a changed `--scope` has no cursor, so requests already open when it starts are never
reported.

`--backlog` changes only that first poll: on a lemon's first subscription to a scope, it
reports the PRs already asking for your review instead of taking them as seen. Once the
lemon has a cursor for the scope, `--backlog` does nothing. `--once` exits after the first
reported event, so a first `--backlog --once` with nothing open keeps waiting for the next
request. To list what is open now at any time, without a waiter or cursor, ask GitHub:

```bash
gh search prs --review-requested=@me --state=open --owner acme
```

One waiter per scope and lemon may run; `--once`, `--codex-thread` and
`--state-dir` work as in `watch pr`. Subscribe through a brief's `## Watching` section:

```markdown
## Watching

- `lemonaid watch reviews --wait --scope org:acme --once`
```

Stop it with `lemonaid watch stop --self reviews`.

## Watching for mentions

`lemonaid watch mentions` wakes a lemon when someone writes `@<you>` (the `gh` user) on a
PR that no lemon is already watching for comments, so a lemon such as HQ can bring it to
you. It is read-only: it never marks a notification read, so it neither depends on nor
changes how you triage them.

```bash
lemonaid watch mentions --wait --scope org:acme --once
lemonaid watch mentions --status --scope org:acme
```

It reports, once each, a direct mention in a conversation comment, a review, an inline
review comment, or the description of a PR opened since the last poll. Each event names
the repo, PR number and title, who wrote it, where (`conversation`, `review`,
`description` or `path:line`), the comment's URL, and its first 200 characters. It does
not report:

- team mentions such as `@acme/ml`, or `@you` inside quoted lines or code;
- anything written by your own account, since lemons post as you, or by bots;
- a mention added later by editing a comment or description;
- a PR some lemon's `watch --self` read in the last 5 minutes with its comments on (an
  author's PR by default), since that lemon hears the comment itself.

Each poll reads your notification threads you participate in, including read ones, that
were updated since the last poll (`gh api notifications?all=true&participating=true`), then
reads the comments of each PR among them. It does not rely on a thread's `reason`, which
is only its latest: a merge after the mention changes it. `--scope` (repeatable) keeps
repos matching `org:NAME`, `user:NAME` or `repo:OWNER/NAME`. Polls run every `--interval`
(3 minutes by default) and pause with every other GitHub reader when the quota runs low.

The first waiter takes current mentions as seen; `--backlog` instead reports the last 24
hours' on a lemon's first subscription to a scope. The cursor lives under the lemon's
Lemon-ID and the scope, like the other [cursors](#cursors), so a restarted waiter reports
mentions that arrived meanwhile. One waiter per scope and lemon may run; `--once`,
`--codex-thread` and `--state-dir` work as in `watch pr`. Subscribe through a brief's
`## Watching` section:

```markdown
## Watching

- `lemonaid watch mentions --wait --scope org:acme --once`
```

Stop it with `lemonaid watch stop --self mentions`.

## Watching for notifications

`lemonaid watch notifications` wakes a lemon, in batches, with your new unread GitHub
notifications, for the `triage-notifications` skill. It is described with the commands it
feeds in [GitHub notifications](github-notifications.md#waking-a-lemon-to-triage).

## Watching files and directories

`lemonaid watch file` blocks until a file or directory changes. It wakes Claude and Codex
the same way the other watchers do.

```bash
lemonaid watch file --wait notes.md --me "MotorHoe (Author)" --once
lemonaid watch file --wait ~/some/inbox --wait other.md --me "MotorHoe (Author)" --codex-thread
lemonaid watch file --status notes.md --me "MotorHoe (Author)"
```

- A file is reported when it is created, removed, or its contents change.
- A directory is reported when a regular file directly in it is added, removed, or
  rewritten. Hidden files and subdirectories are ignored, so a lock file or a `done/`
  folder does not wake anyone.
- `--ignore-removed` reports only arrivals and changes. A file that is removed or moved
  away (for example into `done/` once handled) does not wake the waiter, but the saved state
  still advances past it, so a later arrival is reported normally.
- If a watched path itself disappears, its removal notice can suggest a nearby file or
  directory matching its last recorded identity, using the bounded search described above.
  The watch remains on the original path. `--ignore-removed` suppresses this notice and search;
  removals of children inside a watched directory retain the ordinary listing summary.
- A change is reported once it has been quiet for `--quiet` seconds (2 by default); paths
  are read every `--interval` seconds (5 by default).
- What was last reported is kept per set of paths in the lemon's [cursors](#cursors), so a
  rearmed waiter reports anything that changed in between. The first waiter for a set of paths takes their current state as its baseline.
- `--deadline WHEN` reports once if nothing has been reported by WHEN, and the watch continues.
  WHEN is a duration (`45m`, `2h`, `30s`, `1d`) or an ISO time (local unless it has an offset). A
  duration is anchored when a watch with that deadline first opens and kept in the cursor, so a
  rearm doesn't push it back; changing the deadline anchors it again. A change reported first
  cancels it. To wait on a command, use `lemonaid run` (below) rather than a marker file.

## Watching commands

`lemonaid run` runs a command and wakes a lemon when it exits, whatever hosts it: a tmux window,
`nohup`, another terminal or a plain shell. Nothing in it depends on tmux or a harness's
background tasks.

```bash
lemonaid run --self -- ./deploy.sh --env prod
lemonaid run --lemon <Lemon-ID> -- make test        # where --self can't tell who you are
lemonaid watch command --wait <pid> --once          # a process already running
lemonaid watch command --status <pid>
```

- **`lemonaid run`** resolves the lemon first, and refuses to start (exit 2) when it has no brief.
  It writes `$LEMONAID_STATE_DIR/commands/<its pid>.json` and adds
  `lemonaid watch command --wait <its pid>` to the brief's `## Watching`, then runs the command
  as its child in the same terminal. When the command exits it writes the exit status into the
  record, then exits with that status (128 + N for signal N). It passes SIGTERM and SIGHUP on to
  the command; SIGINT from the terminal reaches the command directly. `--lemon` takes a
  Lemon-ID, channel or brief name, for a new tmux window or `nohup`, where the harness's
  environment that `--self` reads is missing.
- **`watch command --wait PID`** reports once, when the process exits: with the command, its
  directory, exit status and duration when `lemonaid run` started it; `ended without recording
  its exit status` when the wrapper was killed outright or the machine restarted; and `exit status
  unknown` for any other process. A pid with no process when the watch starts is reported at
  once. The process's start time is kept in the cursor, so a later process reusing the pid counts
  as an exit.
- **After the exit is delivered**, the watch removes its own line from the lemon's `## Watching`,
  since a process can't exit twice. A rearm before then reports it; a rearm after is quiet.
- Under `watch --self` the exit arrives in the batch with everything else. The scout host wakes
  on the process's exit through kqueue; elsewhere it is checked every `--interval` (5 seconds).
  Records over a week old are removed when `lemonaid run` next starts.

## Watching Slack threads and channels

`lemonaid watch slack <link>` follows a Slack thread, or a channel's own messages, with your own Slack session, and reports each new message with its author, time, permalink and text; `--match <regex>` reports only the messages whose text matches. Listed under `## Watching`, the scout host's one Slack socket wakes the lemon within seconds of a message, and the subscription ends once the brief is `done` or nothing has been posted for 7 days, its line then leaving `## Watching`. Sign-in, the socket, and what happens when Slack ends the session are in [Following Slack threads and channels](slack.md). `--filter <program>` runs an executable from the Slack filters folder (`[slack] filters_dir`) over a channel's message and reaction events instead, and wakes the lemon only with what it prints ([Running your own filter](slack.md#running-your-own-filter-over-a-channels-events)).

## Watching other lemons

`### Lemons` in `## Now` lists lemons to watch besides your children. A row names a lemon
by Lemon-ID, channel or brief name:

```markdown
### Lemons

| Lemon | Purpose | Watch |
|---|---|---|
| `reviewer.SaltyEbb` | Reviews my PR | blocked, done |
| `other.WordyBin` | Owns the shared fixture | |
```

```bash
lemonaid brief lemon add --self reviewer.SaltyEbb --purpose "Reviews my PR" --to blocked --to done
lemonaid brief lemon set --self reviewer.SaltyEbb --to merge --to needs
lemonaid brief lemon rm --self reviewer.SaltyEbb
```

The Watch column lists the Statuses whose entry wakes you, plus `needs` for a change of
the lemon's Needs. Empty means `merge`, `done` and `needs`. Your direct children are
implicit rows with those defaults; an explicit row for a child replaces them. `brief
check` refuses unknown words, duplicate lemons and malformed tables.

Whatever the Watch column says, every watched lemon also reports, once per occurrence:

- Its harness exited (the SessionEnd hook recorded it, or no harness runs on its terminal).
- Its tmux session or its directory is gone, or no session is attached to its brief.
- It is deaf: idle with no mailbox waiter, with its conversation parked in a Claude Code background job, or with messages that Codex has held for a minute on its idle Codex thread, for 60 seconds, as `lemonaid lemon doctor` derives it.
- It never started: its brief has waited 5 minutes for a lemon (`lemon start` or `place open --brief`) and none has taken it up (`unstarted`). Only a start in the last hour is reported, so briefs left waiting from long ago stay quiet.
- It went idle for 60 seconds with no Status, nothing in `## Now`, and its brief file unchanged since the brief was attached to it (`untouched`). A lemon that takes up its brief writes its Now or Status in its first turn, so this is a lemon that refused or never got going. A brief carried over by a handoff, `/clear` or `brief attach` already has them, and an edit by anyone, the parent included, counts.

A report repeats only after the lemon was healthy (or had a different problem) in between,
so a second exit is a second report. A lemon whose brief is `done` is never reported, since
its session going away is normal.
A first watch, and a lemon newly listed in a row, takes the current state as seen.
A row whose lemon cannot be resolved is logged as a warning and not watched.

`watch --self`, `watch --self --status` and the push scout include these rows.
`watch briefs --children` reports the same liveness for children, and Status and Needs
changes as before.

## Watching children's briefs

`lemonaid watch briefs --children --self` waits for a direct child to enter selected brief
statuses. It follows Lemonaid's Lemon-ID parent links, including child briefs not
attached to a harness yet. Grandchildren belong to their own parent and are not watched.

```bash
lemonaid watch briefs --children --self --once
lemonaid watch briefs --children --self --to merge --to done --once
lemonaid watch briefs --children --self --codex-thread
lemonaid watch briefs --children --self --status
lemonaid watch briefs --children parent.SomeName --once
```

The first run takes existing children as its baseline. Later runs report changes since
that baseline or the last successful delivery, including children linked in the meantime.
By default, only entry into `merge` or `done` wakes the parent. Repeat `--to STATUS` to
select other destination statuses. Needs-only changes never wake, even while the child
stays in a selected status. All ignored changes advance the saved state, so the next
wake reports the latest previous status.

Values must be known brief statuses. A newly linked child wakes only if its current
status is selected. The ask reported with a status event is the first `### Needs <name>`
section (also a bare `### Needs`), or an older `- Needs <name>:` bullet and its
continuation lines. Whitespace and bullet marks are normalized.

A Claude lemon with children cannot end its turn until a watcher for its brief runs: its
push scout or `lemonaid watch --self`. That watcher reads a `watch briefs` row under
`## Watching` as a subscription. While it runs, `watch briefs --children --self` records its
row, prints `push scout running` or `watcher running`, and exits 0 without waiting, and so
does `--status`.

A report can end with your own [event notes](event-notes.md), one for each kind of event in it,
such as `child.done` for a child entering `done`.

### When a done child's place can be cleaned up

A child can go `done` while something still holds its place: one of its own children not
yet `done`, or, for a lemon in tmux, a client attached to its session (`lemonaid brief
children` shows these as `cleanup held: ...`). The waiter then reports the child once more, when nothing holds it:

```text
fix-auth.AceJot: cleanup ready, nothing holds its place now (held by: a client is attached to fix-auth); Status: done (/Users/me/.lemons/brief/2026-10-21-fix-auth.md)
```

This needs `done` among the statuses that wake the waiter, and comes only for children, not
listed lemons or orphans. A child whose cleanup was ready when it went `done`, or that is
cleaned up already, gets no second report. The waiter checks held children every 30 seconds,
and only while one is held. A child in tmux is checked only when tmux reports its sessions
and clients; a child outside tmux is checked on its descendants alone. Its event-note kind is
`child.cleanup_ready`.

### Also watching briefs no live lemon owns

`--orphans` adds every attached brief that has no parent link, or whose parent's session is
gone, to what `--children` watches. A brief a live lemon owns stays out, so a lead's own
children are never reported to its parent. A control-center lemon uses this to hear about
lemons that nobody else is watching.

```bash
lemonaid watch briefs --children --orphans --self --once
lemonaid watch briefs --children --orphans --self --to blocked --to done --once
```

- `--to` defaults to `blocked`, `alert`, `merge`, `approve`, `outside` and `done`; passing
  `--to` replaces that set. `running` stays quiet unless selected, and a child that clears its status never wakes it.
- A Needs ask that appears or changes wakes even when the status does not, which
  `--children` alone never does.
- If tmux cannot list its sessions, a brief that has a parent link counts as owned and
  stays quiet.
- State is kept separately from a plain `--children` waiter with the same `--me`.

Other edits, including progress under `Next` or `Done`, do not wake the parent. Missing
or unlinked briefs are ignored; returning with the same Status and ask does not repeat
an event. A batch gives each changed child's Lemon-ID, Status, current ask, and brief path.
The parent reads those briefs, acts on them, and rearms the same command.

Reads happen every `--interval` seconds (5 by default), and a batch waits for `--quiet`
seconds without further changes to the selected events (2 by default). Ignored changes
do not postpone a pending batch. This reports the latest
observed state, rather than a history of transitions between reads. Without `--once` or
`--codex-thread`, the command keeps printing batches.

State and locks live in the calling lemon's [cursors](#cursors), keyed by inbox database,
parent Lemon-ID, and selected target statuses (and `--me`, with `--state-dir`). Different target sets keep independent state; order and repeated values do
not change the key. Omitting `--to` shares state with explicit `--to merge --to done`. Different parents keep independent state. A second waiter for the same key exits 3;
`--status` exits 0 when one is running and 1 when none is. Delivery failure leaves changes
for the next waiter. This state is separate from document, PR, and external brief watches.

## Recording watches in a brief

When the calling lemon has an attached brief, `watch doc`, `watch pr`, `watch repo`, `watch reviews`, `watch file`, `watch command`, `watch briefs`, and `watch slack` automatically record their restartable command in its final `## Watching` section after startup checks pass. With `--codex-thread`, the recipient Codex thread's attached brief is used instead of caller detection. The recorded command preserves the supplied arguments and their order (with shell-safe quoting), including `--self`, relative paths and a bare `--codex-thread`. Omitted defaults stay omitted; no temporary state-directory path is injected. Restart it from the same project or directory context, with the appropriate harness identity. Rearming the same watch replaces its entry, including changed heads and flags. Different targets and signatures remain separate. Matching context is kept in a hidden `.BRIEF-FILENAME.waiter-context.json` file beside the brief so a later command from another directory or repository cannot replace the earlier watch. If that context is unavailable, ambiguous saved entries are preserved.

The entry survives one-shot events, interrupted waits, and delivery failures so it can be rearmed. `lemonaid watch stop --self` removes it along with the waiter it stops (see below); for a waiter that already exited, remove it with `lemonaid brief waiter rm --self "<unique command substring>"` when the watch ends permanently. The manual `add` and `set` verbs remain available for custom shell waiters. With no attached brief, watching works as before without recording; a failed write to an attached brief prevents startup and reports the error. Status queries, document edit markers, and refused duplicate waits never change the brief.

## Stopping your waiters

```bash
lemonaid watch stop --self              # every waiter you started
lemonaid watch stop --self pr 12        # one kind and target: a PR number, a path, a Lemon-ID, a Slack channel ID
lemonaid watch stop --self mailbox        # your `lemonaid mailbox watch --self`
```

While it runs, each waiter (`mailbox watch`, `usage --watch` and every `watch` kind but `openclaw`) keeps a file under `$LEMONAID_STATE_DIR/waiters/` locked. The file holds its pid, the channel and Lemon-ID of the lemon that started it, what it watches, and the command that rearms it. `stop` signals only waiters registered under the caller's channel whose file is still locked, so it never reaches another lemon's waiter or a process that has since reused the pid. It waits for each to exit, then removes the stopped waiters from the caller's `## Watching`. Waiters started by lemonaid before 0.90.1 aren't registered; stop those by their task or pid.

A waiter stopped by SIGTERM, from `stop` or anything else, prints which waiter it was, who stopped it and the command that rearms it, then exits 143. Who is the command (`watch stop` or `watch restart`) with the lemon and pid that ran it, or "a process outside lemonaid" for a `kill`, a `pkill` pattern or the harness; the lemonaid log records the same line. Never `pkill -f` a waiter command ([why](#never-pkill-a-waiter)).

`watch stop` takes only the caller's own waiters. To reset another lemon's waiters, use [`watch restart <Lemon-ID>`](#restarting-one-lemons-waiters), which leaves that lemon watching what its brief lists. To end one of its watches for good, remove the line from its brief with `lemonaid brief waiter rm --channel <its channel> "<part of the command>"`, then restart it.

### Never pkill a waiter

On macOS, `pkill` reads options only before its first pattern. In `pkill -f "lemonaid usage --watch" -U $(id -u) -n`, the `-U`, the uid and the `-n` are three more patterns. They match every process of yours whose command line contains `-U`, the uid or `-n`. This sent SIGTERM to about 16 lemons and several apps. Stop a waiter with `lemonaid watch stop --self [KIND]`. For `lemonaid usage --watch`, KIND is `usage`. A `usage` waiter has no line in your brief, so `stop` removes nothing for it. If a waiter is not registered, stop it by its task or `kill <pid>`.

## A brief's subscriptions

`lemonaid watch --self` runs one watcher for the lemon's attached brief. The brief
is the source of subscriptions; the watcher reads it again while running, gathers
pending changes into one message, delivers that message and exits. Handle the whole
message, then rearm. `lemonaid wait --self` remains a compatibility alias, sharing
the same lock, mailbox and cursors.

### Declare what to watch

Here is a complete example. Replace the PR URL, paths and reply signature with yours.
`## Watching` goes last; `### PRs` and `### Docs` belong inside `## Now`.

```markdown
# Improve lemon notifications

Brief-ID: notifications.NoteBee

## Now

### Waiting on

- Review of the notification changes and replies to the design.

### PRs

| Work | PR | Review |
|---|---|---|
| Notification changes | [lemonaid#274](https://github.com/petergaultney/lemonaid/pull/274) | [review](~/notes/pr-reviews/notifications.md) |

### Docs

| Document | Purpose | Watch |
|---|---|---|
| `~/notes/design/notifications.md` | Discuss notification behavior | All edits |
| `~/notes/reports/notification-results.md` | Questions about the results | Comments |

## Goal

Implement and review the notification changes.

## Watching

- `lemonaid watch file --wait /tmp/notification-run.log --interval 1 --quiet 2`
- `lemonaid watch doc --wait ~/notes/pr-reviews/related.md --me 'NoteBee (Author)' --no-edits`
```

The rows and commands declare these sources:

| Source | What the unified watcher watches |
|---|---|
| `## Watching` | Supported `watch pr`, `doc`, `file`, `command`, `briefs` and `slack` commands, using their supplied options. These are declarations, not shell commands to execute. |
| `### PRs` | Each PR with comments enabled, regardless of whether an explicit watch line omitted that flag. A pass is reported as `ci-green` after CI was seen running or failed, and otherwise only for an explicit `--ci` line. Each PR wakes only for the events its role needs; see [Roles](#roles). |
| A PR's Review cell | A local review document's unanswered comments and body edits, whatever its Docs row says, because reviewers write findings and verdicts in the body. Obsidian links resolve through configured vault roots. |
| `### Docs` | Unanswered comments on each document; `Watch: All edits` also watches the body. Here and for a Review cell's document, a reply signed with the bare Brief-ID name also counts as the lemon's own, besides its role signatures (`<name> (Author)` and the like) and any `--me` or `--legacy` name from a `watch doc` line for the same document. Documents remain watched while the session exists, including when its brief says `Status: done`. |
| Mailbox | Every pending message for this lemon, included in the same batch as source changes. |
| Children | Direct children entering `merge` or `done`, using the existing child cursor; a child that goes `blocked` or writes a Needs ask for its user doesn't wake its parent, which a `### Lemons` row for that child can change. Also and any child whose harness exits, whose session or place is gone, or that is deaf or dead (see [Watching other lemons](#watching-other-lemons)). An explicit `watch briefs` line selects other statuses or orphan behavior. |
| `### Lemons` | Each listed lemon, child or not, like a child: its Status and Needs changes and its liveness. A row for a child sets that child's wake statuses. |
| A PR URL anywhere else | The PR's merge or close only, with the `mention` role; see [PRs a brief links to](#prs-a-brief-links-to). |

A repeated source is watched once. Explicit options are retained; a PR row forces
comments on, and a Docs row with `All edits` enables edits. A closed or merged PR
is silent on first subscription; an existing subscription reports its closure once
and stops polling it.

### PRs a brief links to

A brief that still links to a PR after it merges or closes is often out of date. So every
pull-request URL in a brief, outside code fences, subscribes its lemon to that PR's merge or
close, and the event asks: `PR #12 is now MERGED, and your brief still links to it: is that
still relevant for your user?` A PR with a `### PRs` row or a `watch pr` line keeps its own
role and gets the same question when it merges or closes.

The question comes only with the event. A link added after its PR closed, such as a history
line under `## Done`, is old news: lemonaid doesn't read the PR again once any watcher has
recorded it closed, and asks nothing. A closed mention isn't watched for a reopen, and a
watcher never reads a PR again, even after a restart, once it has reported the PR merged or the
mention closed. A bare
`PR #N` names no repository and is not subscribed.

Every lemon's PR reads share the machine's one PR poller, so a mention costs a cheap query
per distinct PR, not one per lemon.

The same event names each lemon you may now end: one whose brief names you as `parent:`
and that shares its tmux session with another live lemon (for an author, its reviewers),
once its work is done: this PR is in its PRs table and all of them have merged or closed,
or its Status says `done`. A lemon alone in its session is its place's lemon, which
`place toss` cleans up, so it isn't named. Each gets a line with the command, which
expects its Status as it is now, or `done` (see
[the merge-time hint](lemon-end.md#the-merge-time-hint)):

```text
FrownNag, which you started, is done: end it with `lemonaid lemon end FrownNag.review-lemonaid-592 --expect done --expect approve`
```

To keep a link without the question, also list it under a heading named `No nudge`, at any
level. A PR linked there is never asked about, wherever else the brief links it:

```markdown
## No nudge

- [repo#12](https://github.com/owner/repo/pull/12): the design this work follows
```

To turn the question off for every lemon, set `link_nudge = false` under
[`[watch.pr]`](config.md#watchpr). Links then subscribe nothing, and a merged or closed PR
watched for another reason asks nothing.

The **Watch** column is an enum, not a boolean. Its current values are:

- **Comments:** unanswered comment threads only, of whatever kind the [document plugins](doc-plugins.md) read. `Relay comments`, its name before plugins, still reads as `Comments`.
- **All edits:** comments and body edits, after the document’s quiet period.

The inbox viewer makes document paths clickable, even in backticks. Vault
documents open through Obsidian links; other paths use file URLs and the system
opener (for example, HTML files open in the configured browser). Generated rows
contain explicit links, and manually written path cells are linked in the viewer.
The viewer displays a short filename label, keeps the full target in its tooltip,
and reserves enough table width for both Watch modes. Wrapped labels remain
clickable on every line.

New modes can be added to this enum. `Edits` columns and boolean values are not
accepted. An add/remove operation refuses to rewrite an invalid Docs table,
preserving every existing row until the table is corrected. The command defaults
to `Comments`; select the other mode with
`--watch "All edits"`.

### Maintain the brief

```bash
lemonaid brief watching add --self "lemonaid watch file --wait /tmp/notification-run.log --quiet 2"
lemonaid brief watching rm --self "notification-run.log"
lemonaid brief doc add --self /path/to/design.md "Discuss the design" --watch "All edits"
lemonaid brief doc add --self /path/to/results.md "Questions about the results"
lemonaid brief doc rm --self /path/to/results.md
lemonaid brief pr add --self https://github.com/owner/repo/pull/274 "Notification changes" --review /path/to/review.md
lemonaid brief check --self
```

`--review` with a path also lists that doc under Docs with Watch `All edits`, or upgrades its
`Comments` row, because reviewers write findings and verdicts in the doc's body.
`brief new --child --pr <url> --output-doc <path>` fills an empty Review cell in that PR's
row in the parent's and `--author`'s briefs.

New briefs and templates use `## Watching`. Legacy `## Waiters` headings and
`brief waiter` edit verbs still work. A backticked watch command can have a note
after its closing backtick. Starting a standalone watch records its subscription;
starting `watch doc` also records its Docs row. `Output-Doc:` supplies a document
subscription when the document is not already in the table. `brief check` warns
about linked vault documents without Docs rows.

### Arm, handle a batch, rearm

Read the current PR, documents and work before your first arm: watching reports
changes, rather than replacing that initial inspection.

```bash
lemonaid watch --self --status
lemonaid watch --self --push                 # start a push scout if none runs (Codex: escalated)
lemonaid watch --self                        # Claude without a push scout: a background Bash task
```

A lemon whose `--status` says `push scout running` is already watched (see below). A
Claude lemon whose scout can't start runs `lemonaid watch --self` with
`run_in_background` and `timeout: 2147483647`; task completion wakes the turn. A Codex
lemon whose scout can't start runs `lemonaid watch --self --codex-thread` in an escalated
exec_command session; it queues one batch into the thread and exits, so it is rearmed
after each batch. Do not start another watcher while `--status` says one is running.

A standalone `watch pr --wait` refuses to start (exit 3) while the lemon's unified
watcher runs. It still records its line under `## Waiters`, so the unified watcher
picks the PR up. The two share the PR's cursors, so whichever reports an event first
marks it seen, and the other never reports it. A `--once` waiter left beside a push
scout would wait forever.

The unified command accepts:

| Flag | Meaning |
|---|---|
| `--self` | Select the attached brief and unified watcher. |
| `--channel CHANNEL` | Override caller identity outside normal harness detection. |
| `--status` | Check the shared lock: exit 0 when running, 1 when absent. |
| `--push` | Register a push scout with the scout host and return, unless a watcher already runs. |
| `--codex-thread [THREAD_ID]` | Deliver into Codex; bare means the current Codex thread. |
| `--interval SECONDS` | Brief/mailbox read interval, default 0.5. |
| `--quiet SECONDS` | Batch gathering quiet period, default 2. |

A normal run exits 0 after successful delivery or detachment; exit 2 means startup
or identity setup failed, 3 means another watcher already holds a required lock,
and 1 means a delivery/read failure left changes for the next arm. A forced stop
still follows the registered-watcher stop behavior described above.

A batch can look like this:

```text
[pr: petergaultney/lemonaid, 274] PR #274 head moved aaaaaaaa -> bbbbbbbb; PR #274 CI passed at bbbbbbbb

[doc: /path/to/design.md] 2 new or changed unanswered thread(s) in /path/to/design.md (2 unanswered in all)

Sam:
clarify the defaults

Reviewer:
check the migration

[mailbox] From: another-lemon.MovieLay
Sent: 2026-10-14T13:00:00+00:00

The review is ready.
```

Read every changed source, answer all pending document threads and act on the
mailbox messages, then run the same unified command again. An unchanged unanswered
thread does not create a fresh wake on every rearm. The session may remain idle
with the watcher armed; it does not need repeated model turns to poll.

`--interval` controls brief and mailbox checks (default 0.5 seconds). Unchanged briefs
reuse their parsed subscriptions; brief edits, saved-state changes and child PR
changes refresh the list. Linked paths are resolved again at least every 30 seconds
so a retargeted symlink is eventually followed. `--quiet` controls
batch gathering after the last event (default 2 seconds). Individual watch commands
keep their source polling and quiet options. Documents wait for their own quiet
period, normally 20 seconds, before reporting a body edit. A new comment waits only
until the file has been unchanged for 3 seconds (timed from its last write when its
modification time is plausible, otherwise from when the change was seen; read every
second), and the event lists all unanswered
threads together. A document
still being edited holds back only its own event; other ready sources can deliver.


### The push scout

A lemon's scout keeps watching instead of exiting. Every lemon's scout runs as a thread of
one long-lived process, the scout host (`lemonaid watch host`). `watch --self --push`
writes the lemon's registration to `scouts/<Lemon-ID>.json` in the state directory and
starts the host if none runs; the host runs a scout for each registration and stops one
whose registration is removed or replaced. A scout that ends normally removes its own
registration, and one that fails is tried again 30 seconds later. The host serves only
registrations written against its own database, state and Claude directories, and exits
after a minute with none. It also starts the daily brief sweep (`[brief] archive_idle_days`
in [config](config.md)); no other lemonaid command does.

On macOS (and BSD) the host's scouts sleep on kqueue events instead of polling. An idle
scout wakes when its brief, its mailbox directory, a watched doc or file, its children's
briefs, its Claude session's listing or the session's process changes, or the Codex
process running its thread exits, and otherwise checks everything every 45 seconds, so a
missed event delays a batch by at most that long. After a change, a scout polls at its
usual intervals until the change settles. When it starts, it checks for what changed while
no host ran, then once more after its quiet period. At most two scouts check at once,
which keeps a restart from taking several cores; a check stuck for 30 seconds no longer
holds the others up. PR and repo watches keep their own intervals and don't wait for
others, and elsewhere the scouts keep today's timers. A Codex lemon's scout queues each
batch into its Codex thread with `codex queue`, run with the executable of the Codex process
that runs the Codex thread (falling back to `codex` on `PATH`, which the scout host may not
share with the lemon), and checks before each delivery that some Codex process (a terminal
or the shared daemon) still runs the thread, and exits when none does or the brief is
detached. Between deliveries, where kqueue is available, it lists processes only to find
the one running its thread; after that it learns from kqueue when that process exits, and
every 30 seconds reads what its hooks recorded to notice a `/clear` that moved it to
another thread. Elsewhere it lists every 30 seconds. When `ps` can't be read, the scout
counts the Codex thread as live and keeps delivering. See [Codex setup](codex.md) for what
starts it. A Codex lemon that runs the one-shot `lemonaid watch --self --codex-thread`
while its scout runs is told `push scout running; nothing to rearm`. The rest of this
section describes the Claude scout.

A Claude lemon's scout writes each batch
into the Claude session through the session's inbox socket (listed in
`~/.claude/sessions/<pid>.json`), saves cursors only once the socket has taken the batch,
and exits when the session ends, Claude Code parks it, or its brief is detached. A Left
Arrow on an empty prompt parks a session: Claude Code moves the conversation to a background
job with a new session ID and shows its agents view in the pane. The pane's process keeps
its listing, with the job's ID as `parkedJobId`, and its socket takes a batch without
running a turn. So the scout sends nothing to a parked session: it reads the listing again
before each write, stops when the listing names a job, and starts for no parked session.
Undelivered changes stay pending. It holds the same lock as
`watch --self`, so a second one for the same lemon waits, and the Stop check counts it as
the lemon's watcher. A registration for a new session of the same lemon (after `/clear` or
a resume) replaces the scout still pushing into the old one.

The SessionStart hook, the Stop check and `lemonaid tell` each start one when the lemon
has none and its session would read a pushed message, and so does the live inbox for a
Claude lemon it marks `deaf` (at most once a minute per lemon). A lemon whose `--status`
says `no watcher running` can start its own with `lemonaid watch --self --push`, which
returns at once; starting one where a watcher already runs does nothing. The host's
output goes to `push-scout.log` in the state directory. When the session
would hold the message (bypass-permissions mode without `"crossSessionInbound": "accept"`,
see [Claude setup](claude.md#3-let-lemonaid-push-events-into-each-lemon)), nothing starts
and the lemon falls back to a background `watch --self`. If the socket refuses a batch, the
batch stays pending and the host tries the scout again.

A scout that fails in a row waits 30 seconds before its next attempt, doubling each time up
to ten minutes. From the second failure in a row, `watch --self --status` says `push scout
failing:` with the last reason (for a Codex scout, `codex queue`'s stderr) and exits 1, and
`tell` and `lemonaid lemon` call the lemon deaf with the same reason, even in the moments the
scout holds its lock. A delivery, a scout that stays up for two minutes, or removing its
registration clears it. Restoring the scout for the same session waits out the backoff; a
registration for a new session starts at once.

Each scout logs `push scout started` and `push scout exited normally` or `exited
abnormally` to the lemonaid log, with its Lemon-ID, session and the host's pid. A normal
exit is its session ending or being parked, its brief being detached, a restart, or `lemonaid watch stop`,
which removes the lemon's registration rather than signalling the host. A refused batch or
a crash is abnormal and logged as a warning. A start line with no exit line is a scout
whose host was killed outright; the inbox's deaf-scout revival starts a new host.

Each `watch --self` waiter records its loop's progress in `wait.beat` beside its
lock at most once every ten seconds. One that still holds
its lock but has no progress recorded for two minutes is deaf: it
delivers nothing, so `--status` says `watcher deaf`, the Stop check and `lemonaid tell`
don't count it, and the live inbox marks its lemon `deaf`. Whatever starts a scout
(those same paths, and `watch --self --push`) first stops a deaf waiter, with SIGKILL if
SIGTERM doesn't end it, and starts a new one. A deaf hosted scout is stopped by removing its
registration and is never killed, since that would kill the host. Its undelivered changes stay for the new
waiter, as after `lemonaid watch stop`; the lemonaid log records `stopping deaf waiter`.

`lemonaid watch restart` restarts running `watch --self` waiters, push scouts
included, into the installed lemonaid: name lemons by Lemon-ID, or pass `--self` or
`--all`. Restarting any push scout restarts the scout host, which stops every scout,
re-execs itself, and starts them again from their registrations. Each waiter records its lemonaid version in the registry and restarts on
`SIGUSR1`, even with a batch detected but not yet delivered (cursors advance only on
delivery, so the new process detects it again): it leaves its
loop (a scout logs `exited normally` with reason `restarting on request`) and
re-execs itself with the same arguments. Mailbox messages it hadn't delivered stay in
the mailbox for the new process. Nothing polls for this: the first lemonaid command of
a new version records that version and sends the signal to each waiter that runs from
the same install (`sys.prefix`) and whose loaded lemonaid modules differ from the
installed ones. Each waiter records a digest of the modules it imported, so an install
that changes only, say, the TUI restarts no waiter, and a lemonaid run from a dev
checkout never signals the installed tool's waiters. Commands that start together after
an install take turns on a lock, so each waiter is signaled once. The digest covers only
lemonaid's own modules, so an upgrade that changes only a dependency restarts nothing;
run `lemonaid watch restart --all` if running waiters must load it. An editable install keeps one version, so after editing its source run
`lemonaid watch restart --all`. Waiters from a lemonaid without this command don't
know the signal and are never sent it; `watch restart` stops those instead.

### Restarting watchers after an upgrade

A lemonaid that has `watch restart` restarts its older watchers by itself the first time
any lemonaid command runs after the upgrade. `lemonaid watch restart --all` also
covers watchers that cannot take the signal.

`watch restart` prints each watcher it asked. After `--wait` seconds (default 30) it stops
every asked watcher still running changed code, and every watcher that predates the signal,
with the same SIGTERM as `watch stop`. For a push scout it then starts a new one for the same
session. Any other stopped waiter prints the command its lemon must rearm. A waiter that
doesn't exit prints its pid, and you stop it with a plain `kill <pid>`, never by pattern.

One-shot Codex waiters (`watch --self --codex-thread`) exit after their next batch and the
lemon rearms them on the new code, so they need no step.

To confirm a watcher runs the new version, run `lemonaid watch restart --all` again. It
prints no "older watchers" line once every watcher takes the signal. The registry file
`$LEMONAID_STATE_DIR/waiters/<pid>.json` (default `~/.local/state/lemonaid/waiters/`)
of a restarted watcher also records the new `version`.

### Restarting one lemon's waiters

`lemonaid watch restart <Lemon-ID>...`, run by you or by a lemon's parent, restarts
every waiter the named lemons have, without them doing anything. `--self` does the same
for the caller. Name a lemon by Lemon-ID, channel or brief name, and a lemon whose brief
is attached to no session by its Lemon-ID.

1. The lemon's watcher or push scout restarts, as with `--all`.
2. A lemon with no watcher gets a push scout started for the session its brief is
   attached to. If none can start, `watch restart` says why.
3. Once the lemon's watcher runs (it waits up to `--wait` seconds, longer while the scout
   host restarts), each waiter the lemon started by hand (`watch pr`, `watch doc`,
   `watch slack` and the rest) is stopped if the watcher reads the same source from the
   brief. A started waiter records itself under `## Watching`, so this is the usual case.
   The stopped waiter prints that the lemon's watcher follows it and that the lemon
   shouldn't rearm it.

A hand-started waiter the watcher wouldn't follow keeps running, and `watch restart`
says so: every one, when no watcher runs, and otherwise one whose line is gone from the
brief, or one the watcher reads differently. A watcher resolves a relative path against
its own directory, and it doesn't read a `watch pr` with no repo in its command (unless
the PR is in the brief's `## PRs` table) or a `watch doc --watch-list`.

A hand-started waiter is found by the channel or Lemon-ID it registered under, so one
started before a `/clear` is still found. One run where lemonaid can't tell which lemon
started it (a terminal of its own, without `--channel`) registers under no lemon; stop
it by its pid. `--all` restarts only watchers and leaves hand-started waiters running,
since stopping them would wake every lemon that has one.

### Reconciling scouts

`lemonaid watch reconcile` runs one pass and exits:

- It asks each watcher running outdated code from this install to restart.
- It starts a push scout for each live, idle lemon whose brief isn't `done` and that has no
  watcher, and the Codex restore the inbox runs. A deaf watcher is replaced along the way.

It prints one line per action, or `nothing to do`, and logs the same lines. A pass already
running makes a second one return at once. After an install, lemonaid commands start a pass
in the background until one settles every lemon for that version: a pass that could not
start, could not tell whether a lemon runs, or could not start a scout
is tried again by a later command, a minute apart at most and five times per version. A
command inside a harness's sandbox starts no pass and restarts no watcher after an install;
the next command outside one does. A
session that can never take a scout, such as one that would hold pushed messages, doesn't
count against the pass. A dev checkout's editable install never
starts one this way. Nothing in lemonaid schedules it otherwise; to keep scouts running
while the inbox is closed, schedule it yourself, for example every five minutes:

```bash
# launchd: ~/Library/LaunchAgents/lemonaid.reconcile.plist, ProgramArguments
# lemonaid watch reconcile, StartInterval 300
# systemd: a user timer with OnUnitActiveSec=5min running the same command
```

`[watch] reconcile = false` in the [config](config.md#watch) turns the command and the
install pass off.

### Cursors, delivery and recovery

- **First arm:** take the source's current state as seen, including already completed CI. Unanswered document comments are the exception: they are reported on first arm.
- **Between arms:** per-lemon cursors remember delivered changes, including edits and pushes while no watcher ran. An explicit PR `--head` seeds a missing cursor; it does not override a saved head on each rearm.
- **Successful delivery:** advance event cursors and move delivered mailbox messages to `done/` only after delivery succeeds. Source detector threads wait for that acknowledgement.
- **Failed delivery:** keep mailbox messages and event cursors pending so the next arm can deliver them. No event is acknowledged merely because it was detected.
- **Brief edits:** add or remove subscriptions without restarting. Each invalid line or table error is reported once while valid sources keep running; an incomplete brief write retains the previous readable list. Custom shell commands are not executed.
- **Source failures:** persist the reported failure across rearms and clear it when the source recovers. Each failed GitHub read doubles the wait before that subscription's next read, up to 10 minutes. When GitHub refuses a read for quota, or reports fewer than 100 points left, every GitHub read on the machine pauses until the reset GitHub names, recorded in `$LEMONAID_STATE_DIR/github/paused-until.json`. A lemon hears about an outage or pause once, covering all its GitHub subscriptions, and only after reads have failed for `[watch] github_debounce` (10 minutes by default) with none succeeding; a read that succeeds first ends the outage, so a shorter one wakes nobody. Once told of an outage, the lemon hears once more, when a read succeeds and the machine has gone 30 minutes without a dropped connection; until then a connection that recovers and drops again is the same outage. A drop is two `gh` calls within 5 minutes, by any watcher, that GitHub didn't answer or answered with a server error, recorded in `$LEMONAID_STATE_DIR/github/drops.json`. A query that keeps failing while others are answered stops counting after 30 minutes. The end of a quota pause isn't announced, since its notice names the time. A PR subscription that wakes the lemon only for a merge or close, as a parent's or a brief's link does by default, doesn't report outages. Only awake time counts toward `github_debounce`, and an outage not yet reported starts over when the computer sleeps for over 30 seconds, because after a wake scouts count stale PR snapshots as failed reads until the shared reads refresh them.
- **Shared PR reads:** unified watchers on one machine share their PR reads. The watcher holding `$LEMONAID_STATE_DIR/github/pr-poller.lock` checks every PR a scout watched in the last 5 minutes once a minute, in one small query per 20 PRs, and re-reads PRs in full, up to 5 in a query, only when they changed, or were last read 15 minutes ago (5 while their checks run; merged and closed PRs only when they change). A query GitHub never answers is tried again the next minute. While checks run, a check finishing alone doesn't count as a change. Scouts read its snapshots from `$LEMONAID_STATE_DIR/github/pr/`. While that watcher's heartbeat (`pr-poller.alive`) is under 3 minutes old, a scout never reads a watched PR from GitHub: it uses the snapshot, and counts a snapshot unconfirmed for 5 minutes as a failed read. Scouts read GitHub themselves only for a PR with no snapshot yet, or once the heartbeat goes stale. If that watcher exits, another takes the lock within a minute. Standalone `watch pr` and `watch repo` waiters still read GitHub directly. `watch reviews` keeps its own snapshot, described in [Watching for review requests](#watching-for-review-requests).
- **Document changes during batching:** discard a stale pending doc event and reread it. Missing or deleted documents do not kill the whole watcher.
- **Own changes:** installed own-change hooks suppress recorded edits and pushes by this lemon. Attached Docs and Watching documents are considered between arms too. Tool input must name the edited file. SessionStart and the unified command maintain the cheap per-session shell gate; unbriefed sessions without doc registrations or pushes skip Python.

Cursors live under `~/.local/state/lemonaid/cursors/<Lemon-ID>/`. The unified command
uses the existing detector cursors where their source and options match, including
the default direct-child cursor. Deleting cursors loses that history. Own-change
records live separately under `~/.local/state/lemonaid/own-edits/`.

There is one unified lock per lemon. Codex's mailbox delivery service yields while
it is held so it cannot deliver the same mailbox batch independently. A Codex rearm
waits briefly for a holder that has already delivered to finish saving its cursors;
all post-delivery joins share one deadline.

### Migrate and stop

Stop separately running watchers before switching, while preserving their declarations:

```bash
lemonaid watch stop --self --keep-subscriptions
lemonaid watch --self --status
lemonaid watch --self --push                  # a running push scout needs no arming
```

The SessionStart hook tells attached lemons to read current work and arm the unified
watcher. The Stop hook, for Claude and Codex, requires it when the brief has subscriptions;
a separate mailbox-only watcher is insufficient. Legacy mailbox-only Claude waiting remains
accepted for a brief without other sources.

After upgrading the installed tool, run `lemonaid hooks install` to replace older
hook commands; trust changed Codex hooks again in `/hooks`. This PR does not install
or edit the maintainer's live hook settings. `lemonaid skills install` updates the
packaged guidance (see [Skills](skills.md)).

To end watching:

```bash
lemonaid watch stop --self
```

Stopping running watchers and removing a subscription are different operations.
Remove Docs rows and Watching lines explicitly when their conversations have ended;
stopping a process alone does not erase a Docs or PR table subscription. Keep document
subscriptions while the session exists, even after its work is done. Standalone
`watch doc|pr|file|briefs` commands remain available; OpenClaw's persistent session
watch lists remain a separate workflow.
