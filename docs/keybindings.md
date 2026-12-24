# TUI Keybindings

All keybindings in the `lma` TUI are configurable via `~/.config/lemonaid/config.toml`.

## Default Keybindings

**Every default key that changes something immediately is a capital letter.** Typing
lowercase into the inbox, say because you thought a lemon pane had focus, never archives,
marks read, pins, undoes or touches tmux. Keys that only open a
dialog or a view (`r`, `s`, `a` in a brief view, `/`, `b`, `h`, `S`, `N`, `w`) stay lowercase or
as they were, and `Escape` cancels them without a change.
`Escape` backs out of a dialog, a search or a view (history included) with nothing changed. The exceptions to "capital" are keys with no capital form: `Enter`, the digits, `Shift`+arrows, `Ctrl`+`s`, `Ctrl`+`t` and `+`.

Defaults that changed from earlier releases: `m` mark read is `M`,
`M` mark unread is `Alt`+`m`, `a` archive is `A`, `z` undo is `Z`,
`p` pin is `P`, `f` flip is `F`, the brief view's `d` more
detail is `D`, and the Claude patch key `P` is `Ctrl`+`t`. In the error dialogs that offer an action (archive, copy the resume command), `a` is now `A`; set `dialog_accept` to change it.
Keys you set in `[tui.keybindings]` are untouched; only the defaults moved.

| Key | Action |
|-----|--------|
| `Enter` | Open notification (switches to that session). A click does the same, except clicking the selected row for the lemon already behind the focused scratch pane keeps focus in the inbox. On a group's header, collapse the group or open it. With `[tui] double_activate_focus`, one activation only shows the lemon and a second within `double_activate_ms` takes focus (see [config.md](config.md)) |
| `1`-`9`, `0` | Switch to that session in the list, counting from the top; group headers aren't counted |
| `u` | Jump directly to earliest unread session |
| `Ctrl`+`a` / `Home` | Move to the top row of the list, pins included |
| `Ctrl`+`e` / `End` | Move to the bottom row of the list (see below) |
| `M` | Mark as read |
| `Alt`+`m` | Mark as unread again |
| `H` | Hide/unhide the lemon via its attached brief; `/` search includes hidden lemons |
| `e` | Edit the lemon's brief in your editor, merged with what the lemon writes meanwhile (see below) |
| `A` | Archive (remove from list) |
| `s` | Snooze session (pick a duration) |
| `S` | Toggle snoozed view |
| `U` | Show usage over the inbox, a brief or the grove: each limit window's pace, projection and reset, worst first; `U`, `q`, `Escape` or `Backspace` closes it |
| `Space` | Open the [grove](grove.md): groups as blocks, sessions as trees, each lemon in a place that stays put. `Space` again closes it. A click on the attention bar at the top of the inbox or the brief view does the same |
| `w` | Show or hide the folded sessions, including hidden lemons, when `[tui] fold_statuses` is set or attention mode is on |
| `!` | Turn [attention mode](config.md#attention-mode) on or off: rows only for what needs you, with a count of everything at the top |
| `N` | Show or hide your notes under the sessions, when `[tui] notes` is set |
| `P` | Pin the session below any other pins, or unpin it (`lemonaid inbox pin`, `inbox unpin`) |
| `Shift`+`↑` / `Shift`+`↓` | Move a pinned session up or down one slot; on a group's header, move the group |
| `Z` | Undo the last inbox change (`lemonaid inbox unarchive` restores an archived session from a script) |
| `r` | Rename session (clear to revert to auto-name); on a group's header, rename the group |
| `Tab` | Collapse or open the group of the row under the cursor, its header or one of its lemons |
| `G` | Name a new group of the session, its children and theirs ([groups.md](groups.md#editing-in-the-inbox)) |
| `+` | Put the session in a group, picked from a list or named new; in the list, `Tab` shows or hides inactive groups ([groups.md](groups.md#editing-in-the-inbox)) |
| `-` | Take the session out of the group it's drawn under; on a group's header, delete the group |
| `b` | Show the session's brief in the left sidebar when available, otherwise a popup (see below) |
| `R` | Resume the selected detached session when available |
| `Ctrl`+`s` | Save scratch pane size explicitly (follow mode; also available with autosave) |
| `F` | Move the scratch pane between top and left |
| `h` | Toggle history view |
| `/` | Search inbox and archived sessions as you type; in history, filter archived sessions |
| `g` | Refresh |
| `?` | Toggle the key hints (see below) |
| `q` / `Escape` | Quit. In the scratch pane, `Escape` only backs out of a view, search or brief; `q` hides the pane |
| `Q` | Quit `lma` entirely, including from the scratch pane, where `q` only hides it |
| `↑` / `↓` | Navigate list |

`H` writes `Hidden: yes` using the same checked edit as `lemonaid brief hide`,
or removes that line to unhide. The list updates immediately, selecting the next
row or the previous one at the end. A lemon without an attached brief gets a notice.
The status line reports each toggle for ten seconds, including why a hidden lemon
stays visible. In history and snoozed views, return to the inbox before
using `H`. While the search box has focus, `H` types a search character; move to
a result with Down to hide or unhide it.

Hidden lemons still appear when focused, pinned, deaf, blocked, or in a specially
ranked brief status. Search with `/` to find a hidden lemon, then press `H` on its
row to restore it to the default list.

`e` opens the selected lemon's brief in your editor (`$VISUAL`, then `$EDITOR`, then
`vi`), in a tmux popup over the window, or in place of the inbox outside tmux. In a brief
view (`b`, in the sidebar or its popup) it edits the brief shown, when the view shows one;
the popup opens the editor in place. `lma` does the edit itself, starting only the
editor; `lemonaid brief edit` does the same from any terminal, given a Lemon-ID, a channel
or a brief's name:

- **You edit a copy, not the brief.** The copy shows the brief as lemonaid's edit
  verbs see it, with its frontmatter's fields (`Brief-ID:`, `Status:`, `Parent:`,
  `Groups:` ...) as header lines under the title. The other frontmatter keys
  (`created`, `contributors` ...) aren't in it, and stay as they are.
- **When you quit, lemonaid merges your change with what the lemon wrote meanwhile,**
  and writes the result with the same checked edit as the `brief` verbs, so one that
  would fail `lemonaid brief check` is refused. That edit re-reads the brief just
  before replacing it; a write that lands between that re-read and the replace is
  still overwritten.
- **If you and the lemon changed the same lines,** the brief is left alone and the
  copy shows both, between `<<<<<<< your edit` and `>>>>>>> the brief now`. You
  choose to edit the copy again (`e`) and resolve them, or stop (`s`): the brief
  stays as it is, and the copy is kept where it says. `lma` asks in a dialog, the
  CLI at its prompt. A refused edit asks the same.
- **The lemon is told what changed,** as a message in its mailbox with the diff, so
  its next write to the brief starts from your version rather than its memory of
  the old one. Quitting without a change writes and sends nothing.
- **An editor that exits with an error applies nothing,** such as Vim's `:cq` after
  a `:w` (Emacs: `M-: (kill-emacs 1)`, or `M-x server-edit-abort` under
  `emacsclient`): you get the same choice to edit again or stop.

Rows retained after their terminal pane closes show a `detached` marker. When the
saved session details are insufficient to resume one, its marker also says
`resume unavailable`. Enter, click, and `R` attempt to resume a detached row.
An unavailable terminal never removes a row from brief navigation: up/down
keeps its brief visible, with instructions for resuming. Resume error dialogs
stay open until Escape or Enter, so continued arrows do not dismiss them.
For tmux, resuming opens a new window in
the recorded session when its identity still matches. If that identity is no
longer available, it uses the session only when the saved directory identifies
exactly one. Otherwise, a dialog shows the resume command and lets you copy it
to paste into the session you choose. It never starts another tmux session.

If a Claude or Codex session's directory has been removed, the resume command
uses its nearest surviving parent directory. Claude loads the saved transcript
by its path; Codex receives an explicit `--cd` override. The conversation is
preserved, but the deleted directory and its files are not recreated. Restore
the directory through your configured place commands if you need its files.

The key hints occupy the bottom row for the first 10 seconds, then hand it back to
the unread/read counts. `?` brings them up again and cancels that timeout, so they
stay until you press `?` a second time. `?` is not configurable.

`Ctrl`+`e` stops at the last row you can see. A folded group stays folded, and the
lower table of sessions from other terminals is skipped, since none of them can be
switched to. In history and the snoozed list the two keys move within that list. In a
search box or a dialog, `Ctrl`+`a`/`Ctrl`+`e` and `Home`/`End` move the text cursor as
usual, and a brief view leaves them to its own scrolling.

### Family indicators

Press `?` for the indicator legend alongside the keys. Use Up/Down or PageUp/PageDown to scroll the reference in either layout. Bright `↑` on the highlighted row's visible direct children points toward their parent; bright `↓` on its visible parent points toward its child. These arrows follow the cursor without activating a session, including across groups and the other-terminals list. A group header clears the relationship arrows.

The dim count beside the emoji and pin describes the row's own children: `↓3` means three active direct children, all shown; `↓1/3` means one shown out of three active. Hidden and folded children count toward the total; archived and snoozed sessions do not. Duplicate group rows count once.

### History mode

When a session has an attached brief, its status appears after its name.

| Key | Action |
|-----|--------|
| `Enter` | Resume selected session (replaces current terminal; from the scratch pane, see below) |
| `c` | Copy resume command to clipboard |
| `T` | Spawn a tmux session around the selected session |
| `/` | Filter by name, cwd, branch |
| `h` | Exit history |

From the tmux scratch pane, `Enter` opens the session in a new window of its
recorded tmux session, or of the one session working in its directory, and
switches there. When no such session exists it starts one, as `T` does. The row
returns to the inbox on its new pane. If the resume cannot start, a dialog says
why and offers to copy the command.

### Search mode

After Enter successfully switches or resumes a session, search closes and the full inbox returns. Set
`[inbox] close_search_on_switch = false` in [config](config.md#inbox) to keep
the query and results. Failed switches and resumes leave search open. The
new-session resume shortcut keeps search open.

Press `/` from the inbox to filter session and attached brief names, messages, channels, directories, and branches. Matching inbox rows keep their order and formatting; nonmatches disappear as you type. Inbox matches fill the list first. When space remains, archived matches appear below a divider; the bottom line counts both sections even when the archive is hidden. Enter or Down moves from the search box to the inbox matches, and Down from the last inbox match moves to the archive when shown. Enter switches an inbox session or resumes an archived one. Escape restores the full inbox.

### Snoozed mode

| Key | Action |
|-----|--------|
| `Enter` | Wake the selected session now (returns it to the inbox) |
| `S` / `q` / `Escape` | Back to the inbox |

The inbox tables, brief views and optional notes panel keep the content you are reading in place during
background updates, without briefly displaying another scroll position. Changes
above the viewport adjust the offset to keep the same
content visible. If that content is removed, the next surviving content stays in
place, within the scrollable range. Cursor movement, search, the wheel and scrollbar
dragging still scroll when you request them.

## Brief

When the scratch pane follows on the left, `b` shows the selected lemon's brief
in place of the inbox without leaving the inbox pane. When that lemon is in another
window, the main pane follows it there, as with the arrows below. Up/down arrows (or the configured
`up_down` keys) move between briefs. Each brief is drawn at once and the main pane
follows it to that lemon a moment later, while focus stays on the brief. A dot before
the lemon's name means its inbox entry is unread; `M`, `Alt`+`m`, `r` and `Z` mark it read,
mark it unread, rename it, and undo, as in the list, and `e` edits the brief shown (see
[above](#default-keybindings)). `U` shows the usage view over the brief; `U`, `q`, `Escape` or
`Backspace` closes it. `q` or `Escape` restores the inbox. `prefix+b` toggles
the brief from the lemon pane. The brief stays open when you switch windows or sessions, by the grove or any
other way, and shows the brief of the lemon in the window you land in. A window with no lemon of its own, such as
a shell, keeps the brief you were looking at, still as that lemon's. Whenever the pane shows a brief, it checks in the
background that the brief is its window's lemon's, and shows that lemon's brief if not.

The brief's top line is attention mode's summary from the top of the inbox, drawn the same way: each
status's badge counts its lemons in the column the inbox gives that status, right-justified as on the group
bars. When a lemon's brief enters a status, that status's badge pulses, brightening and fading every two
seconds, for 10 seconds ([`status_pulse_seconds`](config.md#tui)).
`prefix+l` focuses the scratch pane and keeps the brief; use the mouse wheel to scroll
the brief while staying in the lemon pane.

Otherwise, `b` opens a tmux popup over your client. Both views start each lemon with its inbox
card, opened up: name and model, then tmux location, directory and branch, then status, brief age,
and each `PR #N` or pull-request URL in the brief, with its live state (`open`, `draft`, `merged`,
`closed`) when [`[brief] pr_state`](config.md#brief) is set. The card uses the inbox's colours, including the filled headline for `alert`, `blocked`,
`merge`, `approve`, `outside`, `done` and `running`. Below it come the brief's `Needs` part in the attention colour, then the rest of
`## Now` with `Done` last (or an older session's `.z/brief.md`), the rest of the brief below a
rule, and the brief's path at the bottom.

Bare `.md` paths under an Obsidian vault in [`[brief] vaults`](config.md#brief) open in
Obsidian, and bare
`https://` and `obsidian://` URLs are shortened to a label (`lemonaid#74`, a note's name). Each
label is a terminal hyperlink (OSC 8) in its own colour, so cmd-click opens it from any line it
wraps onto; tmux passes hyperlinks through when `terminal-features` includes `hyperlinks`. A plain
click on a link in the sidebar, in text, a heading or a table, opens it with `open` (`xdg-open` off macOS), which sends each scheme
to the app registered for it. Markdown links and code
spans are left as written.

A session with several lemons, opened from a window with none, starts with the session's name on a
bar in the theme's primary color (yellow is kept for statuses), then one card for every lemon recorded in it, located by window (`w2`). A lemon
without an attached brief uses the `.z/` brief named for it, or an unclaimed `brief.md`, and
otherwise says it has none. The lowest-numbered window's
lemon shows its whole `## Now`, the others only their `Needs` and one line each of `Running` and `Waiting on`.


### Questions

A brief can explain what its lemon needs from you in a `## Questions` section after
`## Now`: one `###` entry per `Needs` bullet that asks something, named with that bullet's
label. A bullet's label is its text up to its first colon, or the whole bullet, ignoring
bold and case, so `- **retry policy:** which one?` is explained by `### retry policy`.
Both views show each entry under its bullet, and mark the first question selected with `▶`.
Bullets with no entry, and briefs with no `## Questions`, show as before.
An entry whose heading matches no Needs bullet appears as a warning in the brief view;
`brief check` reports the same mismatch.

A `Needs` bullet can instead link to a heading in a Markdown file, as a path
(`decisions.md#Retry policy`) or an `obsidian://` link resolved through `[brief] vaults`.
That section's body, up to the next heading of the same or a higher level, is the bullet's entry,
and the question keys work on it unchanged. A `## Questions` entry for the same bullet wins.
`brief check` warns when a linked heading does not exist.

| Key | Action |
|-----|--------|
| `[` | Select the previous question |
| `]` | Select the next question |
| `a` | Answer it: type one line, Enter sends it, Escape cancels |
| `Y` | Send `Yes, approved` for the selected question immediately |
| `D` | Ask the lemon for more detail |
| `t` | Start a thread with a question for the lemon: type one line, Enter sends it, Escape cancels |
| `v` | Go to each of the brief's threads in turn |
| `R` | Reply in the thread `v` went to |
| `z` | Collapse or open the thread `v` went to; a click on any thread's question does the same |
| `X` | Delete that thread for good, after you confirm |

An answer to a need that a thread asks goes into [that thread](briefs.md#threads-in-a-brief). Any
other goes to the brief's lemon the way `lemonaid tell` sends it, as
`Answer to <label>: <text>`, from your `$USER`. When the brief's Status is `blocked`,
`alert`, `merge` or `approve`, the answer ends with a line naming what else is under `Needs`, so the
lemon remembers to update its Status. More detail sends
`More detail needed on <label>: rewrite that entry in ## Questions`. Neither needs tmux,
and a lemon not running yet gets them when it starts. A line along the bottom of the view
names the keys that apply, only a thread's own once `v` has gone to one. They are set by `question_previous`, `question_next`, `answer`,
`answer_yes`, `more_detail`, `new_thread`, `next_thread`, `reply_thread`, `fold_thread` and
`delete_thread`, each one key (see [Keys given by name](#keys-given-by-name)).

See [threads in a brief](briefs.md#threads-in-a-brief). In a view of several briefs, `t` starts one with the lemon whose brief is at the top of the view.

Press `q` or `Escape` to close the popup. `lemonaid brief
show <session> --popup` uses the same sidebar-or-popup behavior from any pane, and can be bound to a tmux key (see [tmux.md](tmux.md#brief-view)). The popup has a yellow border and uses 90% of the
client width up to a 140-column maximum.

The Children section omits children whose briefs say `Status: done`, plus archived children
whose recorded working directory is gone. Archived children with an existing directory stay
visible for cleanup. This also applies to `lemonaid brief show`; use `lemonaid brief children
--all` to inspect completed children.

## Snooze

`S` holds a session out of the inbox until a time you pick. Type a duration
straight away (`45m`, `2h`, `3d`, `1w`, or `morning`; a bare number means
minutes) and press Enter. Days and weeks count mornings: `1d` wakes at the next
09:00, `3d` at the third. With the box empty, Enter takes the highlighted
preset: 30 minutes, 3 hours, 1 day, or 4 days. Up and Down move the highlight.
`[inbox] snooze_presets` and `snooze_day_starts` change the presets and the
09:00 (see [config.md](config.md#inbox)).

When the timer expires the session returns with the status it had when you
snoozed it: one that was demanding attention comes back unread, one that was
merely idle comes back read. Nothing is ever hidden permanently — `S` lists
every snoozed session with its wake time, and `lemonaid inbox snoozed` shows the
same list from the shell.

New agent output cancels a snooze early. Snoozing means "not this state, not
yet"; if the session produces something new, it wants you again.

A lemon can snooze its own row with `lemonaid inbox snooze --self 2h` (or
`morning`, or `--clear`), in the same syntax. That snooze lasts through the
lemon's turn ends, since the lemon sets it mid-turn; a permission prompt or a
question still wakes it. See `lemonaid for-lemons snooze`.

## Jump by grove key

Every row shows its lemon's key in [the grove](grove.md) before the session name, as `5s`: the
group's block digit, then its tree's letter, then a dot and the letter (`5.s1`) for the tree's second lemon,
`5.s2` for its third, and so on. Each group header shows its block's digit.
A lemon keeps its key as the list reorders, and `l` is always a group's lead. A group with more trees than letters gives the rest a comma and a letter (`5,a`, and `5.,a1` for that tree's second lemon).

Typing a digit opens a bar at the bottom that takes the rest of the key, listing the block's
trees, and switches to the lemon it names, exactly as selecting it would. `Escape` cancels.

History has no keys. There Enter resumes rather than switches, and a resume is
too costly to hang on a key or two.

The non-switchable table has no keys. Those sessions belong to terminals this
one cannot switch to, so a key would name a row it cannot act on.

Set `jump_by_number = false` to leave the digits unbound.

### Naming a lemon by its key

The keys also name lemons when you talk to one: tell a lemon "clean up 5e" and it runs `lemonaid key 5e` to find out what that reaches. A tree's key (`5e`) lists every lemon on the tree, main one first; a dotted key (`5.e2`) just that lemon; a block's digit the whole block. `lemonaid keys` lists every lemon's key.

An inbox lists only the lemons it can switch to, so its block digits depend on the terminal it runs in. `lemonaid key` reads the keys of an inbox in its own terminal, takes `--terminal tmux|wezterm|cmux|any` for another, and notes when another terminal's inbox reads the key differently. `--json` prints each lemon's key, group, tree, channel, name, Lemon-ID, status, place, directory, session and brief, the terminal, and any other terminal's reading. It saves nothing.

## Undo

`Z` reverses the last change you made to the inbox, and keeps going back through
earlier ones. Actions that only change a session's state are undoable — archive,
mark-read, snooze, rename, and group edits. Actions that reach outside the inbox are not:
hiding edits a brief (press `H` again to reverse it), while switching to a
session and resuming one both do something to your terminal that
restoring a database row wouldn't take back.

Each undoable action shows a toast naming what it did, so an accidental archive
tells you what just disappeared instead of leaving you to guess. Undo history
lives for the lifetime of the TUI session and is not persisted, since a snapshot
stops being meaningful once other processes have written to the same rows.

## Configuration

Add a `[tui.keybindings]` section to your config:

```toml
[tui.keybindings]
quit = "q"
select = ""  # additional keys for select (Enter always works)
refresh = "g"
jump_unread = "u"
mark_read = "M"
mark_unread = "alt+m"  # a key name, not a set of characters
archive = "A"
hide = "H"  # hide/unhide through the attached brief
edit_brief = "e"  # edit the attached brief in $EDITOR, merged with the lemon's writes
snooze = "s"
snoozed_list = "S"
usage_view = "U"
pin = "P"
group_tree = "G"  # make a group of the session's tree
group_add = "+"  # put the session in a group
group_remove = "-"  # take it out of its group; on a header, delete the group
group_color = "C"  # save a color for the group under the cursor
move_pin_up = "shift+up"
move_pin_down = "shift+down"
first = "ctrl+a"  # the top row; Home always works too
last = "ctrl+e"  # the bottom row; End always works too
undo = "Z"
rename = "r"
brief = "b"  # show the session's brief
brief_key = ""  # a second key for brief, as a key name
inbox = "i"  # in a brief view, back to the inbox list
group_key = "tab"  # collapse or open the group the cursor is in
history = "h"  # toggle history view
search = "/"  # search inbox and archive sessions; filter in history
copy_resume = "c"  # copy resume command (history)
tmux_resume = "T"  # spawn tmux session from history
resume_detached = "R"  # resume a detached inbox row
dialog_accept = "A"  # accept the offer an error dialog makes (archive, copy the resume command)
save_size = "ctrl+s"  # save scratch pane size explicitly (also with autosave)
flip_position = "F"  # move the scratch pane between top and left
fold = "w"  # show or hide folded sessions ([tui] fold_statuses or attention mode)
attention = "!"  # turn attention mode on or off
notes = "N"  # show or hide your notes (needs [tui] notes)
question_previous = "["  # in a brief view, the previous question
question_next = "]"  # in a brief view, the next question
answer = "a"  # in a brief view, answer the selected question
answer_yes = "Y"  # in a brief view, send "Yes, approved" immediately
more_detail = "D"  # in a brief view, ask for more detail on it
new_thread = "t"  # in a brief view, start a thread with a question for the lemon
next_thread = "v"  # in a brief view, go to the next thread
reply_thread = "R"  # in a brief view, reply in that thread
fold_thread = "z"  # in a brief view, collapse or open that thread
delete_thread = "X"  # in a brief view, delete that thread, after you confirm
jump_by_number = true  # a digit starts a grove key, as 5s
up_down = ""  # arrow key alternatives (see below)
```

For example, to use `o` for selecting sessions:

```toml
[tui.keybindings]
select = "o"
```

### Keys given by name

`brief_key`, `group_key`, `dialog_accept`, `move_pin_up`, `move_pin_down`, `first`, `last`, `question_previous`, `question_next`, `answer`,
`answer_yes`, `more_detail`, `new_thread`, `next_thread`, `reply_thread`, `fold_thread` and `delete_thread` name one key each, written the way Textual writes it - `"tab"`,
`"shift+up"`, `"ctrl+k"`, `"K"` - or as the character itself (`"("` is
`"left_parenthesis"`). They are the exception to the rule below: their value is a single key
name, not a set of one-character alternatives. Set any of them to `""` to leave it unbound.

Loading the config warns on stderr when one key is bound to two actions in the inbox list
or in the brief view, the `up_down` keys and arrows included. The question keys act only in
a brief view, so `a` answers there and `A` archives in the list.

`group_key` defaults to `Tab`. Set `brief_key = "tab"` and `group_key = ""` instead,
and a tmux binding which opens the scratch pane can be followed by Tab to reach the
brief. Either way Tab is taken before Textual's own focus-next, except in the snooze, rename and help dialogs and in the history
filter, where it still moves focus.

### Multiple keys per action

Most action fields accept one keybinding per character. `save_size` instead
names a single key, such as `"ctrl+s"` or `"H"`. For example:

```toml
quit = "qQ"  # both 'q' and 'Q' will quit
```

The footer shows the first configured key.

### Arrow key alternatives

The `up_down` field accepts a 2-character string for up/down navigation:

```toml
# Vim-style
up_down = "kj"

# Norman WASD-style (right hand)
up_down = "ri"
```

Leave empty (the default) to use only arrow keys.

## Non-configurable keys

- `Enter` - built into the DataTable widget
- `Escape` - always bound to quit (in addition to configured quit key)
- `Home` / `End` - the top and bottom of the list, alongside `first` and `last`
- `Ctrl`+`t` - patch Claude binary (only acts when Claude is unpatched)

### Harness handoff

`Alt+h` on a live lemon opens a destination harness/preset picker. Choose cooperative
handoff (fresh outgoing notes, replacement in its pane) or recovery (saved context,
no final outgoing turn, verified process replacement in the same pane). A second dialog names the source and destination
and requires confirmation. Recovery is selected manually; Lemonaid does not detect
exhausted credits or choose recovery automatically. Escape or Cancel at either step
makes no changes. Confirmed Recovery stops the outgoing process and starts its
replacement in the same pane; it creates no extra window or second live lemon. See
[Harness handoff](for-lemons.md#harness-handoff) for CLI selection and recovery details.
