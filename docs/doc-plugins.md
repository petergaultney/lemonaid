# Document plugins

`lemonaid watch doc` knows no comment format. A document plugin is a command that finds the comment threads in a document and removes them from its body; lemonaid runs every configured plugin on each snapshot it reads and does the rest: polling, quiet periods, cursors, delivery, own-edit attribution and brief bookkeeping.

[Relay Comments](#relay-comments) is the plugin configured by default. It ships in the same package as lemonaid (`lemonaid-relay-comments`) but talks to it only through the protocol below; neither imports the other. [marj](https://github.com/calebgregory/marj), review comments kept in Python and Markdown files, is another, installed on its own (`marj doc-plugin`); its README has the config to add.

## Configuring plugins

```toml
[[watch.doc.plugins]]
name = "relay-comments"
command = "lemonaid-relay-comments"

[[watch.doc.plugins]]
name = "my-format"
command = "/opt/bin/my-format --strict"
```

With no `[[watch.doc.plugins]]` entry, lemonaid runs Relay Comments alone. A list replaces that default, so include `relay-comments` to keep it; `[watch.doc] plugins = []` turns every plugin off, and `watch doc` then reports body edits only.

- `name` keys the plugin's threads in each waiter's saved cursor. Changing it makes waiters report that plugin's unanswered threads once more.
- `command` is split as a shell would split it, but no shell runs it. A bare program name installed in lemonaid's own environment is found there, so waiters need no PATH that includes it.
- Order matters for the body: each plugin removes its comments from what the plugin before it left. Every plugin reads the same original text for threads.

## The protocol

A plugin is a long-running process. lemonaid starts it once, the first time a lemonaid process (a waiter, the scout host, the inbox) needs it, and sends it one request at a time on stdin; the plugin answers each on stdout. Closing stdin means exit. stderr goes to lemonaid's own stderr, so a waiter's log shows it.

The plugin's first line, before any request, is its version:

```text
lemonaid-doc-plugin 1
```

A request names the operation and the document, then its fields, such as the reader's names for `threads`, then the document's text as a counted run of UTF-8 bytes, with LF line endings: exactly the snapshot lemonaid read.

```text
threads /notes/plan.md
name Mo (Author)
name Mo
text 1234
<1234 bytes of the document>
```

The answer is `ok <n>` and exactly n bytes of UTF-8, the operation's result below, or a one-line `error <message>`:

```text
ok 57
<57 bytes>
```

Any other line the plugin writes is a notice, which other kinds of plugin use to report events between requests; lemonaid ignores notices from a document plugin, and keeps waiting for the answer. The process model and framing live in `src/lemonaid/plugins/`, shared by every kind of plugin.

The path names the document; use it to decide the format (a `.py` file, say), not to read the file again, except in [`write-comment`](#write-comment-optional), which writes it. A `body` or `threads` result must depend only on the request: lemonaid keeps the latest result for each document, operation and reader with a digest of the text, so a waiter that reads an unchanged document every second asks nothing.

A plugin that doesn't say hello, answers `error`, exits, or takes more than 10 seconds to start or to answer fails that call (see [Failures](#failures)); lemonaid closes it and starts it again on a later call, no sooner than 10 seconds after the failure, so a broken plugin isn't started on every poll. A failure is printed once, when it happens.

### `body`

Answer with the text with this plugin's comments removed: the prose people wrote, which lemonaid compares to report body edits and to recognize a lemon's own edits. A plugin that finds none of its comments answers with the text unchanged. Keep any text a comment highlights, as Relay does; the body is only compared and diffed, never written back.

### `threads`

The request's `name` lines are the reader: every spelling of its signature, its `--legacy` names, and the Brief-IDs of the brief it signs for (its current one and any it was rerolled from). A plugin whose comments carry an id beside a display name can match the id, so a lemon's replies stay its own after its name changes. Answer with one record per thread, each a `thread` line followed by its fields, one `<field> <value>` per line:

```text
thread 3f2a9c1d
last Sam Rivera
waiting
gist Sam Rivera: is this true?
text Sam Rivera:
text is this true?
note Reply by appending a block after the thread's last one.
```

| Line | Meaning |
|---|---|
| `thread <key>` | Starts a thread. The key has no spaces and changes whenever the thread does (a new reply, an edited comment), so a changed thread wakes the reader again. Keys need only be unique within the plugin. |
| `last <author>` | Who wrote last, as the document names them. Stalled-review detection uses it to see whether a PR's author or reviewer answered last. |
| `waiting` | The thread waits on the reader named by the call's names. The plugin decides what that means: Relay says a thread waits when its last block is not signed with one of the names. |
| `text <line>` | The comment to show in the wake, one line each; lines join with newlines. Cut it to a size you choose; lemonaid cuts a whole wake at 30000 characters. |
| `gist <line>` | One line for a reminder of a thread already reported. Default: the text on one line, cut to 100 characters. |
| `span <start> <end>` | Optional. The passage the thread is about, as code-point offsets into the text, end exclusive. The stand marks it in a vault note it shows. |
| `comment <author>` | Optional, any number, in order. One comment of the thread, which the `at`, `lemon` and `body` lines after it describe, up to the next `comment` or `thread`. The stand shows each in a vault note's comment panel; without them it shows the thread's `text`. |
| `at <time>` | After a `comment`: when it was written, in ISO 8601. |
| `lemon` | After a `comment`: a lemon wrote it. |
| `body <line>` | After a `comment`: one line of it. |
| `resolved` | Optional. The thread is resolved. |
| `note <line>` | Anywhere: a line shown ahead of this plugin's new threads in a wake, such as how to answer them. |
| `incomplete` | Anywhere: the plugin could not read every thread, so a thread missing from this reading may still be there. |

lemonaid ignores lines it does not know, so a plugin may print fields a later version will read.

### `comment` (optional)

The stand ([stand.md](stand.md#commenting-on-a-vault-note)) asks for this to add a person's comment to a vault note. It asks each plugin in `[[watch.doc.plugins]]` in turn, and the first that has this operation writes the comment. Its fields, in this order, come between the path and the text:

```text
comment /notes/plan.md
author Ada
start 120
end 134
at 2026-12-17T20:00:00Z
body Is this still true?
body (a second line of the comment)
text 1234
<1234 bytes of the document>
```

`start` and `end` are the selected passage, as code-point offsets into the text, end exclusive. A reply has `re <thread key>` in their place, where the key is one the plugin gave in `threads`. `at` is the time in UTC, and each `body` line is one line of the comment. Answer with the whole new text of the document. lemonaid writes it in place of the file, only if the file hasn't changed since the person read it, so the plugin never writes the file itself, unless it has `write-comment`. Answer `error` with a sentence the person can act on when you can't add it there, such as a range that splits a comment; the page shows it and keeps their draft. A plugin without this operation answers `error unknown operation comment`, and the stand asks the next one; when none has it, the page says so and keeps the draft.

### `write-comment` (optional)

The same request as `comment`, under the name `write-comment`, for a plugin that writes its own files, such as one that holds a lock or routes writes to an open editor. The stand asks it first, right after checking that the file still holds the text the person read. The path is the file to write. Add the comment to the file the way your own tools do, only if what you would write to (the file, or an editor's buffer that holds it) still holds exactly the request's text: that last comparison, just before you write, is yours. Then answer `ok 7` with the text `written`. Answer `error` with a sentence the person can act on when you won't, such as when the file has changed; the page shows it and keeps their draft. A plugin without this operation answers `error unknown operation write-comment`, and the stand asks it for `comment` instead and writes the file itself. Any other answer but `written` also reads as not having written. If the plugin exits or times out instead, the stand can't tell whether the comment went in, so it asks no other plugin and tells the person to look at the note before sending again.

### A plugin's own commands

`lemonaid <name> <args>` runs the plugin's command with `<args>` after it, and with `LEMONAID` in its environment: the command that runs this lemonaid, shell-quoted, for host commands such as `brief id --self --json`. A plugin uses this for commands of its own, such as writing a reply. With no arguments lemonaid starts it with protocol requests on stdin, so a plugin tells the two apart by its arguments. A plugin named like one of lemonaid's own commands gets no such command.

### Failures

A failed `body` call means lemonaid has no body for that snapshot: the poll reports no body edit and settles nothing, and a lemon's own-edit hook records nothing, so the edit wakes its waiter once rather than being missed. Linked brief questions and task facts fall back to the text with its comments in it.

A failed `threads` call reads as `incomplete` with no threads. lemonaid keeps every key that plugin reported before, so a thread is not reported again when the plugin recovers, and delivers nothing new from it. A complete reading drops the keys of threads that no longer wait, so a thread that waits again is reported again.

## What lemonaid does with the results

- **A wake** lists each plugin's new waiting threads (notes first), then, under `watch --self`, reminders of ones already reported. The cursor advances only after the wake is delivered.
- **Body edits** compare the plugins' body with the body as last reported, after the quiet period. A lemon's own edits are recorded as digests of that same body.
- **Brief readers**: a Needs bullet that links to a heading shows that section's body; a task's file facts list headings found in the body.
- **Stalled reviews** read `last` from every plugin's threads.

## Relay Comments

The [Relay](https://relay.md) Obsidian plugin writes a thread as an optional `{==highlight==}` followed by blocks `{{authorId="..." author="...">>text<<}}` with nothing in between; blocks inside Markdown code are examples and are skipped. A thread waits on the reader until its last block's `author` (else `authorId`) is one of the reader's names, or its `authorId` is one of them. Its body keeps highlighted text and removes the blocks. Its `text` lines open with the passage the thread is about, quoted and labeled as the document's text with its line number and nearest heading: the highlight, or for a comment with no highlight the line it sits on. A passage is cut at 1500 characters; the comment is cut only at 4000. Its `span` is the highlight, and each block is a `comment`. Its keys are the same digests waiters saved before Relay was a plugin, so an upgrade reports nothing twice.

Lemons write comments with the plugin's own commands rather than by hand, so a block is always signed by the lemon that wrote it:

- `lemonaid relay-comments reply <doc> <key>` appends a block to the thread with that key, and `lemonaid relay-comments comment <doc> --on <text>` highlights text that occurs once and starts a thread on it. The comment is read from stdin; `--role` picks the signature's role.
- The signer comes from `$LEMONAID brief id --self --json`. A lemon with a brief signs with its Brief-ID's name and the role its signature for the doc names (`watch doc --signature`), or `--role`, with the Brief-ID as `authorId`; any other name in that signature is ignored. A lemon without a brief signs with its harness's name and its channel. A caller lemonaid can't identify is refused.
- Each thread's wake text ends with its `reply:` command, and a note ahead of new threads says to answer only that way.
- A block whose name and id disagree with the rest of the document gets a `Warning:` line in its thread's wake: a person's name on a block Relay didn't write (Relay leaves out an `authorId` equal to `author`), a person's id under another name, or a Brief-ID under another lemon's name.

## Testing a plugin

`tests/doc_plugins/fake_plugin.py` is a complete plugin in plain Python with no lemonaid imports, and `tests/doc_plugins/test_watching.py` runs `watch doc` with it. Talk to your own by hand the way lemonaid does:

```sh
{ printf 'body notes.md\ntext %s\n' "$(wc -c < notes.md)"; cat notes.md; } | my-format
```
