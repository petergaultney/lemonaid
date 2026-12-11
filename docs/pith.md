# pith: review comments in a file

pith keeps review comments in the file they are about: small anchor markers in the body
mark the text a thread is about, and every comment is one JSON line in a section at the
end of the file that we only ever append to. Editors render the threads beside the text;
the raw file is not meant to be read as a conversation. It has a CLI (`pith comments`), a
language server (`pith lsp`) with nvim and emacs clients, and a lemonaid document plugin
(`pith doc-plugin`), so a lemon's doc waiter wakes for your comments.

Python and Markdown files are supported.

pith ships in lemonaid's package but is not part of lemonaid: it imports nothing from
lemonaid, and lemonaid imports nothing from it. pith asks lemonaid for what it needs with
lemonaid's own commands (`lemonaid brief id --self --json`, `lemonaid watch doc
--signature`, `lemonaid inbox add --under` and `lemonaid inbox read`), and lemonaid runs
it as a [document plugin](doc-plugins.md).

## Setting it up

Install lemonaid with the `lsp` extra, `lemonaid-inbox[lsp]` (for an editable install,
`uv tool install -e '.[lsp]'`), and add to lemonaid's config:

```toml
# pith: review comments kept in your files (docs/pith.md)
[plugin.pith]
author = "Caleb Gregory"   # what your own comments are signed with; else your login name

# pith reads its comments first; Relay reads what pith leaves of the body
[[watch.doc.plugins]]
name = "pith"
command = "pith doc-plugin"

[[watch.doc.plugins]]
name = "relay-comments"
command = "lemonaid-relay-comments"

# Enter on a "lemon replied in your file" row opens the file in your editor
[inbox.openers]
editor = "pith editor open {path} --lemon {under} --focus"

# the review-guide skill; install it with `lemonaid skills install review-guide`
[[skills.sources]]
name = "pith"
command = "pith skills-dir"
```

pith reads `[plugin.pith]` itself, from the same file lemonaid reads
(`LEMONAID_CONFIG`, else `~/.config/lemonaid/config.toml`); lemonaid ignores the table.
pith keeps its own state (unread replies, the editor servers' sockets, file locks) in
`PITH_STATE_DIR`, else `~/.local/state/pith`.

## Anchors

An anchor's id is the id of the thread's first comment. Markers and the threads section are spelled `lma:` (`[lma:Id]`, `[lma:threads]`), as they were before pith was a plugin: files already hold many of them, so the spelling stays.

| Marker | Where | What removing it removes |
|---|---|---|
| `# [lma:SleepRib]`, `# [/lma:SleepRib]` | Python, alone on a line | its line and the line ending after it |
| `<!-- [lma:SleepRib] -->`, `<!-- [/lma:SleepRib] -->` | Markdown, inline | only itself |
| `<wbr><!-- [lma:SleepRib] wbr -->` | Markdown, inline, where a comment starts a line's text (see below) | only itself, its own `<wbr>` included |
| `<!-- [lma:SleepRib]: -->`, `<!-- [/lma:SleepRib]: -->` | Markdown, alone on a line | its line and the line ending after it |

A marker with no closing marker is a point anchor.

```python
def f():
    # [lma:SleepRib]
    results = executor.map(work, items)
    # [/lma:SleepRib]
    return results
```

- A marker's *carrier* is what removing it removes, and its spelling alone decides it, as
  the table says, so editing the text around a marker never changes it. A marker spelled
  for its own line that has other text beside it carries only itself; one on the body's
  last line, which has no line ending, carries just the line. The anchored text runs from
  the end of the opening carrier to the start of the closing one.
- In Markdown, a comment doesn't change how the document renders. CommonMark reads a
  line whose text starts with `<!--` as an HTML block rather than Markdown, even a
  list item's or a block quote's text, or a line in the middle of a paragraph, which
  it then ends. So pith writes an opening marker after the line's block syntax,
  next to the text: after a heading's `#`s and inside a table row's first cell as is,
  and after a list item's or block quote's markers, or at a paragraph line's start,
  with an empty `<wbr>` in front, spelled `<wbr><!-- [lma:X] wbr -->`. `<wbr>` is a
  workaround: an HTML word-break opportunity, which renders nothing, so the line no
  longer starts with `<!--`; it belongs to the marker, which says so with ` wbr`, and
  goes when the marker does; a `<wbr>` anyone else wrote is left alone. A closing
  marker goes before a heading's closing `#`s, a trailing backslash or a table row's
  last `|`. A comment is refused where no marker can be invisible: in YAML
  frontmatter, on a table's delimiter row or an empty heading, or starting on a
  thematic break or a setext underline (one that ends on either gets its closing
  marker on a line of its own after it). Whatever the rules place, pith renders
  the document with and without the markers (CommonMark with tables, through markdown-
  it-py) and refuses the comment if the HTML differs, as on a link reference
  definition.
- pith writes inline Markdown markers around the selected text, trimmed of
  whitespace at its ends. It writes the own-line spelling around a fenced block,
  indented like the fence so a fence inside a list item stays inside it, and on a line
  that holds only markers, where an inline marker would change what the others remove.
  It never writes inside an existing marker or between a CR and its LF.
- A Python point anchor covers the line below it. A Markdown point anchor is a position.
- Ranges may nest or overlap.
- Markers inside Python strings and Markdown code (code spans, and fenced and indented
  code blocks wherever a CommonMark parser finds them, in lists and quotes too) are
  text, not markers. A Python marker is a whole line in the file as written, so a comment after a
  string's closing quotes is code. A selection that starts or ends inside code grows to
  cover it. Around a fenced block, each marker takes a line of its own, so the fence
  still starts its line, and a point at or inside a fence goes on its own line before
  it. A closing fence may be longer than the opening one.
- A Python marker never goes inside a string that spans lines or after a backslash
  continuation: the range grows a line at a time until it is outside both. It can't go
  above a shebang or an encoding line, which Python reads by position.
- A Python file with a string that is never closed, which is common while typing, can't
  be commented on or stripped until the string is closed. Its threads are still read,
  and the open string is reported as an error.
- Inserted markers and records use the file's line ending. pith doesn't write to a
  file that ends lines with a bare CR.
- Before it returns an edit, pith parses the result and refuses the edit unless it
  reads back exactly what it added: the new comment once, its anchor, every marker and
  anchor that was there before, and no new errors. It also refuses an id the file
  already uses.
- An id matches `[A-Za-z][\w-]*` and is unique in the file. pith makes ids with
  WordyBin. `threads` is reserved.

## The threads section

```python
# [lma:threads]
# {"id": "SleepRib", "author": "Sam Lee", "at": "2026-11-19T19:40:00Z", "body": "why not `yield_results`?"}
# {"id": "TinOwl", "re": "SleepRib", "span": [8, 22], "author": "BraveFig (Author)", "at": "2026-11-19T19:41:12Z", "body": "it fails fast"}
# {"resolves": "TinOwl", "author": "Sam Lee", "at": "2026-11-19T19:50:30Z"}
```

```markdown
<!-- [lma:threads]
{"id": "SleepRib", "author": "Sam Lee", "at": "2026-11-19T19:40:00Z", "body": "..."}
-->
```

The header is a whole line at column 0, exactly as shown, so an indented or quoted example
is text. In Python the section starts at the header and runs to the end of the file; in
Markdown it is one HTML comment at the end of the file. The one line ending before the
header belongs to the section, since pith always writes one there. In Markdown we
write `>` as
`\u003e` inside it so a body can't close the comment.

| Record | Fields |
|---|---|
| Comment | `id`, `author`, `at` (ISO 8601, with a UTC offset of zero), `body` (Markdown), and `"by": "lemon"` on a comment `pith comments` wrote; a comment without it is a person's |
| Reply | a comment with `re`, the id of the comment it answers, and optionally `span`: `[start, end]`, a range of characters in that comment's body |
| Resolution | `resolves`, `author`, `at` |

- A comment without `re` starts a thread, and its anchor has its id. A thread whose anchor
  is gone is an *orphan*.
- A resolution closes the comment it names and every reply below it.
- Readers keep fields they don't know.
- Records are only appended, except by `strip` and by deleting a comment, which only the
  editor offers (see below). A body never changes once written, so a `span` stays valid.
- Removing every marker and the section, which `strip` does, gives back the file as it
  was before any comment, with one exception: a comment on a last line that has no line
  ending leaves one there. Empty lines just above the section go with it, since a
  formatter may add some (ruff wants two before a top-level comment after a function). `strip` removes only markers whose id is a thread's first
  comment in the file, so a marker-shaped example stays even where the reader takes it
  for a marker. It refuses an id with two opening or two closing markers, or a closing
  marker before its opening one, since one may be an example, and it refuses a Python file with a string that is never
  closed, a Markdown section with no closing `-->`, and a section with a line that isn't
  a record, since it can't tell what is safe to remove.

## Reading threads

- Threads come in the order their anchors appear, orphans last. Replies form a tree, each
  comment's replies in the order they were written.
- A comment *waits on* a name when it is a leaf, it is not in a resolved branch, someone
  else wrote it, and it is meant for that name: a person's comment and a comment that
  starts a thread are meant for everyone, and a lemon's reply only for the author of the
  comment it answers. So two lemons answering one person don't wake each other, and a
  reviewer lemon's new thread still reaches the author lemon. A comment whose replies
  were all resolved still counts as answered.
- A duplicate id, a `re` or `resolves` that names no comment, an anchor with no comment,
  a time that isn't UTC, and a line that isn't JSON are errors. pith reports them and
  never rewrites the file to fix them. Threads leave out a comment whose id an earlier
  record used, and any comment in a cycle of replies.

## Reading and writing comments from a shell

`pith comments` reads and writes the threads, so nobody writes the JSON by hand. It
makes each comment's id and timestamp, keeps the file's line endings, and replaces the
file in one step. A write the model refuses leaves the file as it was and exits 2.

```sh
pith comments list <path> [--unanswered (--self | --me <name>)] [--resolved]
pith comments add <path> --lines <a>[-<b>] [--quote <text>] (--self | --as <name>) <body | ->
pith comments reply <path> --re <id> [--after <id>] (--self | --as <name>) <body | ->
pith comments resolve <path> <id> (--self | --as <name>)
pith comments strip <path>
```

- `list` prints each thread's anchored lines and its comments as a tree, and leaves
  resolved branches out unless `--resolved`. With `--unanswered`, it prints only the
  threads with a comment waiting on `--me`, and marks those comments `UNANSWERED`. It
  prints format errors to stderr and exits 1 when there are any.
- `add` and `reply` print the new comment's id. A body of `-` is read from stdin. The
  comments they write are marked as a lemon's (`"by": "lemon"`).
- `--self` signs with the signature the calling lemon's own doc waiter counts as its own
  for that file, which `lemonaid watch doc --signature` prints. With `list
  --unanswered`, it counts that signature as yours. A lemon that signs with it can't
  drift from the name its own waiter matches.
- `reply` to a comment that already has replies needs `--after`, the id of its newest
  reply you have read, and refuses while a newer one exists, printing the comment and the
  replies you haven't read; a first reply needs nothing. Two replies to one comment are
  fine once the second writer has seen the first. The check runs on the text the reply is
  written into, under the writers' lock and through the editor server alike.
- `add --quote` anchors on that text within `--lines`, where it must appear once. Only
  Markdown can anchor part of a line; in Python an anchor covers whole lines.
- A lemon's `add` or `reply --self` also shows a row in lemonaid's inbox, one per file
  and lemon, so the person hears of it with the file closed: `lemonaid inbox add
  "pith:<lemon's channel>|<path>" … --under <lemon's channel> --hide-when-read`, named
  `↳ 💬 <file> · N unread` and showing the latest reply. lemonaid draws it under that
  lemon and drops it once read ([inbox-items.md](inbox-items.md)); Enter on it runs the
  `[inbox.openers]` `editor` command. pith keeps which replies are unread itself. The
  editor marks those unread when the file opens and drops each one the person reads, and
  the row is marked read (`lemonaid inbox read --channel`) once none is left. A reply
  removed from the file (stripped or deleted) is dropped too, since it can't be read any
  more: when `pith comments strip` writes the file, and when an editor saves a buffer
  that has lost it, so a strip sent to an unsaved buffer counts once the buffer is saved.
  Only comments the file held are dropped, and none when its threads can't be read
  whole. A comment written to the file posts its row while it holds the file's lock, so
  a strip can't come between the two. When lemonaid can't be reached, the comment is
  still written and the command says the inbox wasn't told.
- A write follows a symlink and changes the file it names, whose extension decides its
  kind. If the file changes while a command computes, whether an editor saved it or
  another command wrote it, `reply`, `resolve` and `strip` start again from the new text,
  up to three times, and `add` refuses, since its line numbers may name other code by
  then. A save that lands in the instant between the last check and the replace is still
  lost from the file; the editor holds it unsaved.
- pith's own writers of one file take turns, so two commands never lose each other's
  comment. A command that waits more than five seconds for its turn, such as behind a
  suspended one, refuses and asks you to try again.
- `--lines` counts lines from 1, and the empty line after a file's last line ending is
  not one.
- `--as` and `--me` take the signature a lemon uses in Relay and on GitHub,
  `SleepRib (Author)`. `--me` also counts the spaced spelling, `Sleep Rib (Author)`.
- When an editor running `pith lsp` has the file open and its buffer has unsaved
  changes, a write goes to that buffer instead of the file, and reaches the file when
  you save. A buffer without unsaved changes is left to the editor to reload, and writes
  made before it reloads go to the file too. `list` reads a buffer with unsaved changes,
  so it shows unsaved comments and replies. A write refuses while the buffer and the file
  have both changed since they last matched, until you save or reload, and `add` refuses
  if the buffer changes between the command reading it and the server writing to it. The
  server learns of your typing a moment after you type, so a write in that moment can
  still go to the file; the editor then asks which version to keep.

## The editor server: `pith lsp`

An editor starts `pith lsp` over stdio for its Python and Markdown buffers. It needs
the `lsp` extra: install lemonaid as `lemonaid-inbox[lsp]` (for an editable install,
`uv tool install -e '.[lsp]'`). The server uses full document sync and reparses each
buffer on every change, so it sees what you type before you save. It sends:

- A diagnostic at each anchor, a hint with the author and first line of the thread's
  first comment and its reply count, and an error at each format error.
- `pith/threads`, a notification with `uri`, `version` and `threads`, on open and
  whenever the buffer's comments, resolutions or set of anchors change, and when a client
  asks with `pith.refresh`. An edit that only moves text sends nothing, so a client
  tracks each anchor from where the last notification put it. Each thread has an `anchor`
  range, or `null` for an orphan, and its `comments` in tree order, each with `id`, `re`,
  `span`, `author`, `by` (`lemon` or `person`), `at`, `body`, `resolved` and its `depth`
  below the first comment, and `markers`, the ranges of its own markers, each the `range`
  of what removing it removes and that `text`, for a client that hides them.

Clients write comments through `workspace/executeCommand`, each with one object argument,
and the server answers with `workspace/applyEdit`:

| Command | Argument | Returns |
|---|---|---|
| `pith.comment` | `{uri, range, body}` | `{id}` |
| `pith.reply` | `{uri, re, body, span?, quote?}` | `{id}` |
| `pith.resolve` | `{uri, id}` | `{}` |
| `pith.delete` | `{uri, id}` | `{}` |
| `pith.reanchor` | `{uri, id, range}` | `{}` |
| `pith.refresh` | `{uri}` | `{}`; sends `pith/threads` again |
| `pith.seen` | `{uri, ids}` | `{}`; drops these comments from the file's inbox row, which is marked read once it lists none |

`delete` removes a comment, every reply below it and their resolutions, and for a
thread's first comment its markers too; with the file's last comment, the section goes
as well. `reanchor` moves a thread's markers to the range. Both are the editor's alone:
the socket `pith comments` writes through refuses them, so a lemon can't delete a
comment or move a thread.

A command the server declines fails with LSP's `RequestFailed` (-32803), the reason as
its message, and `data.reason` set for the two a client can act on: `diverged`, the file
changed on disk since the buffer last matched it and no edit went out (reload an
unmodified buffer, then send again; after an edit went out, the reason is null, since a
resend could write the comment twice), and `moved`, the buffer changed while the server
wrote a comment (choose the text again).

A reply's `quote` is the text its `span` covered when you chose it; the server refuses
the reply (`moved`) when the comment no longer says that.

These comments are signed with `[plugin.pith] author`, else your login name. Set it to
the name your Relay comments carry, so a thread names you the same way in code and in a
vault.

The server also listens on a socket in pith's state directory (`lsp/<pid>.sock`, with a
record beside it), through which `pith comments` writes to an unsaved buffer and a
lemon reaches your editor:

```sh
pith editor open <path> [--line <n>] [--lemon <channel>] [--focus]
pith editor notify <message>
```

`open` shows a file in an editor with `window/showDocument`, and which editor depends on
whether the call names a lemon.

- With `--lemon`, as the inbox opener does with the row's lemon (`{under}`), the file opens
  beside that lemon: in the editor in its terminal workspace, which lemonaid reports
  (`lemonaid lemon where`), else in a new one there. Editors elsewhere aren't tried, even
  one whose workspace holds the file, since it may be in any terminal workspace. When
  lemonaid can't open an editor beside the lemon, `open` exits 1, and the inbox falls back
  to the row's URI.
- Without it, or with an empty `--lemon` (a row drawn under no lemon), `open` asks in turn,
  passing to the next when none answers: the servers whose workspace holds the path; the
  one in the terminal workspace of the lemon whose latest reply there you haven't read;
  the one in the caller's own; and failing all, a new editor beside that lemon, or beside
  the caller when a lemon runs the command. With no server answering and no lemon, it
  prints why and exits 1.

A server that doesn't answer passes the choice to the next. A new editor is `$EDITOR`
(else nvim), started with `+<line>` before the file, as vi and emacs take it, in a new
window or tab beside the lemon (`lemonaid lemon open-beside`; see
[open-beside.md](open-beside.md)). Only nvim and emacs (`emacs` or `emacsclient`) have a pith
client, so pith warns that any other editor opens the file without its comments. The program is found on `PATH` first,
so a missing one fails here and the inbox falls back to the row's URI.

Without `--line`, the file opens at the anchor of the thread holding that lemon's latest
reply you haven't read, if there is one. Without `--focus` the cursor stays where it is;
with it, lemonaid also brings the editor's pane forward (`lemonaid go --pane`), from a
pane of the same tmux server or WezTerm instance. When several servers qualify for a step,
the one that already has the file open wins, then one whose workspace holds it, then the
one in the caller's terminal workspace, then the newest; an editor that doesn't say
quickly whether it has the file open goes last. A terminal workspace is a tmux session or
a WezTerm workspace (`pith.location`); cmux has none, so there the caller's terminal
workspace doesn't count. `notify` shows a message, and with no server prints why and exits
1.

## The nvim client

pith ships an nvim client beside the server, as a plugin directory that
`pith editor nvim-path` prints. It needs nvim 0.12. Put the directory on
`'runtimepath'`, set it up, and enable the server:

```lua
vim.opt.rtp:append(vim.trim(vim.fn.system({ "pith", "editor", "nvim-path" })))
require("pith").setup({
  -- these are the defaults
  keys = {
    comment = "<leader>cc", resolve = "<leader>cr", thread = "<leader>ct", panel = "<leader>cp",
    delete = "<leader>cx", move = "<leader>cm", autosave = "<leader>cw", unread = "<leader>cu",
    next_unread = "]u", prev_unread = "[u",
  },
  autosave = false, -- save the file after each comment
  -- true in a buffer without threads leaves the comment and panel keys to the
  -- buffer's own mappings, such as another comment plugin's in a vault doc
  yield_to = function(buf) return false end,
})
vim.lsp.enable("pith")
require("pith").start_server() -- so `pith editor open` reaches nvim before a file is open
```

`vim.fn.system` waits for Python to start; to keep startup fast, ask with
`vim.system` and set up in its callback, as enabling after startup attaches the
server to the buffers already open.

- **Threads.** The client lights up the text each thread is about, puts the first
  line of its first comment after it (on a line of its own below when the line would
  wrap), and hides the markers. `:PithMarkers` shows them again. When a hidden marker is
  no longer where the last notification put it, as after moving one by hand, or the
  notification described an older version of the buffer, the client asks for the
  threads again, at most once per version of the buffer. A Markdown window hides markers only while its `'conceallevel'` is
  above 0, so a renderer that raises it while it draws decides when.
- **Comment.** `<leader>cc` on code opens a small window to write a comment on the
  line or the selection; `:w` sends it and `q` keeps it as a draft. In the panel, the
  same key replies to the comment under the cursor, about the
  selected part of it if there is a selection.
- **Read.** `<leader>cp` opens the panel, every thread of the buffer beside it;
  moving through it lights up each thread's text, and `Enter` jumps there.
  `<leader>ct` on a thread's anchor moves you to that thread in the panel, onto its
  first unread comment if it has one, opening the panel if it is closed.
- **Resolve.** `<leader>cr` resolves the thread under the cursor, or in the panel, the
  comment under the cursor and its replies.
- **Delete.** `<leader>cx` deletes the thread under the cursor, or in the panel, the
  comment under the cursor and its replies, after asking.
- **Move.** `<leader>cm` with a selection moves a thread's anchor to it, asking which
  thread when the file has several.
- **Replies.** A lemon's comment that arrives while you work is unread until you read
  it in the panel: moving the cursor onto it there reads it, and nothing in the file
  does. Its thread's sign shows `●` by the anchor, and in the panel the dot is beside
  each unread comment. A line at the bottom says what arrived and how many comments in
  the file you haven't read, with `pith` yellow while any are, and counts down as you
  read. In the panel, `]u` and `[u` jump to the next or previous unread comment and
  read it; in the file, they jump to the next or previous thread with one.
  `<leader>cu` shows only threads with unread comments in the panel, opening it if it
  is closed, for every buffer until you press it again; a thread you read meanwhile
  stays until you turn the filter off. A reply under a resolved comment is unread too:
  the panel shows the resolved comments around it while you read it. A reply written
  while the file was closed, which its inbox row lists, is unread when the file opens;
  each one you read drops off the row, and the row is marked read once it lists none.
- **Saving.** `<leader>cw` turns on saving the file once the server confirms a comment,
  reply, resolve, delete or move, so a lemon hears of it at once; it is off when nvim
  starts, so a batch of comments goes out on one `:w`. A failed save is reported and
  the comment stays in the buffer.
- **Drafts.** The client saves what you write as you type, in nvim's state
  directory, and deletes it once the server confirms the comment. A refusal, a closed
  window or nvim exiting keeps it, the comment key offers it again on the same file,
  and `:PithDrafts` lists what is left.
- **A lemon's writes.** The client watches each file the server has open, and reloads
  a buffer without unsaved changes when a lemon writes its file. When the server
  refuses a command because the file changed before nvim noticed (`diverged`), the
  client reloads an unmodified buffer and sends it once more. A comment checks first
  that the text you chose is still there, and asks you to choose it again if not,
  keeping your draft.
- **`pith editor open`** shows the file in a vertical split of the current tab,
  or in the window already showing it, and leaves the cursor where it was unless
  given `--focus`.

## The emacs client

pith ships an emacs client beside the server, in the directory `pith editor emacs-path`
prints. It needs emacs 30. Put the directory on `load-path` and set it up:

```elisp
(add-to-list 'load-path
             (string-trim (shell-command-to-string "pith editor emacs-path")))
(require 'pith)
(pith-setup)
```

It meets the same stories as the nvim client, with emacs's conventions: the keys are
under `C-c ;`, the marks are in the left margin (a terminal frame has no fringe), the
panel is a side window, and you write a comment in a buffer at the bottom, where `C-c C-c`
sends it and `C-c C-k` keeps a draft. The client's
[README](../src/pith/lsp/emacs/README.md) lists the keys and has a recipe that gives evil
users the nvim client's keys.

- **Its own connection.** The client runs `pith lsp` over a JSON-RPC connection of its
  own, not through eglot, since eglot gives a buffer one server and a Python buffer's
  is its type checker. So the client sends the buffer's text to the server itself and
  applies the server's edits to the buffer in one undo step.
- **A lemon's writes.** A buffer without unsaved changes reloads through
  `auto-revert-mode`, which the client turns on in pith's buffers unless
  `global-auto-revert-mode` is on.
- **Drafts** are in `pith-drafts-directory`, held with emacs's own file locks, so a
  second emacs never takes a draft the first has open, and a draft an emacs held when it
  crashed is free again.
- **`pith editor open`** shows the file in the frame you last used: in a window already
  showing it, else in a new window beside the selected one. One emacs daemon may have
  frames in several terminals, and the server can't tell the client which one is beside
  the lemon, so the frame you last used stands in for it. The server records the terminal
  of the frame selected when it started (an `emacsclient -t` frame carries its client's
  `TMUX` and `WEZTERM_PANE`), so `--focus` brings that terminal forward.

## Watching a file for comments

With `pith doc-plugin` in `[[watch.doc.plugins]]`, `lemonaid watch doc` asks pith for a
Python or Markdown file's comments that wait on the lemon, and for its body without pith's
markers and section, so adding a comment or replying is never a body edit. A comment
waits on a reader as `pith comments list --unanswered` decides: someone else's comment
with no reply, outside resolved branches; a lemon's reply waits only on the author it
answers, so two lemons answering one person don't wake each other. The wake lists the
waiting ids and how to answer them, and a comment wakes the reader again when it
changes. A threads section pith can't read whole is reported incomplete, so its
comments aren't reported again when it is fixed. Listed before `relay-comments`, pith
hands Relay the body without its comments.

## Review guides

pith's `review-guide` skill, from the `[[skills.sources]]` entry above and optional, so it
installs only when named (`lemonaid skills install review-guide`), has a lemon write a guide
after each round of changes, ordered for reading, open it with `pith editor open`,
and watch it and the changed files. The lemon answers each comment in its thread with `--self`, leaves
resolving and deleting to you, and before a commit strips the threads and checks that none
is staged.
Put your preferences for guides in `~/.lemons/skills/review-guide/overlay.md`.

## Known limits

- Marking a reply row read in the inbox (`M` in `lma`) dismisses the replies it showed,
  but pith learns of it only at its next change to that file's replies, when it reads the
  row back from lemonaid. Until then the editor still shows those replies unread, and
  reading them there doesn't bring the row back. A snoozed row isn't dismissed.
- A pith process that stops between lemonaid showing a file's first row and pith
  recording the row's id can't tell, on its next try, whether the person has dismissed
  that row since, and shows it again.
- The editor `pith editor open` starts beside a lemon is `$EDITOR`, and only nvim and
  emacs, with the client set up, show comments in it. An editor that doesn't take `+<line>` gets it
  anyway. A lemon in cmux or an OpenClaw session
  gets none, since lemonaid records no workspace to open it beside.
- When lemonaid can't be reached, a reply row stays as it was, and pith shows it again
  with the next change to any row.
- A watched link that is pointed at a file of another kind (`notes.md` from a Markdown
  file to a Python one) keeps being read as the old kind until the text changes:
  lemonaid keeps a plugin's answer for the same path and text.

- A reply's inbox row learns it is gone only when `pith comments strip` or a save
  in an editor running `pith lsp` removes it. A reply that leaves the file another
  way (a `git checkout` or `stash`, an editor without the server), or that was written
  into an unsaved buffer and removed from it before any save, keeps its row unread
  until the person marks it read.

- In Markdown, a code span that runs over several lines, one of which is exactly
  `<!-- [lma:threads]`, is read as the threads section, and `strip` removes it. Write
  such an example in a fenced block instead.
