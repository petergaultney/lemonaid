# PO boxes

A PO box is a second mailbox for a lemon, in a shared folder that teammates' lemonaids can write, so lemons on other machines can message it. It isn't the lemon's main address: mail is picked up from it, and reading it is the same as reading the local mailbox, except each message says it came from afar. The folder is synced as ordinary files on each person's disk (an [Obsidian Relay](https://relay.md) shared folder works), so lemonaid only reads and writes a directory and has no network code.

## Setup

Everyone taking part attaches the same shared folder and points lemonaid at it:

```toml
[po-box]
root = "~/work/vault/lemon-post"   # the shared folder, as it appears on this machine
owner = "sam"                      # this person's folder name under lemons/; default $USER
keep_read_days = 7
```

### Several shared folders

A machine can take part in more than one shared folder, such as a personal one and a team's. List the others after `root`:

```toml
[po-box]
root = "~/notes/lemon-post"
owner = "sam"

[[po-box.folders]]
root = "~/team-vault/lemon-post"
owner = "sam.k"   # the name this person goes by there; default the owner above
```

- A lemon's box opens in every attached folder, each under that folder's owner name, and the watcher reads them all.
- `tell owner/lemon` looks through the folders in config order and sends through the first one where that address has a box. Its `From:` uses this machine's owner name there, and its `Reply-To:` names the sender's own box in that same folder. A reply to it is routed the same way, so when two lemons share more than one folder, it may go back through an earlier folder than the one the message used.
- Mail for a lemon with no box is held in the first folder where its owner has a live box, or in the first folder.
- `po-box list` ends each line with the box's folder.

Use a shared folder that isn't backed up to git or published anywhere: messages are short-lived, and the folder sees a delete for every message read past `keep_read_days`.

With Relay, messages travel only while Obsidian runs with the folder attached, on both ends. A message to someone whose Obsidian is closed waits on the Relay server until it opens.

## Giving a lemon a PO box

A lemon has a PO box when its brief says so. Setting up `[po-box]` on a machine is the one confirmation: after that, a lemon there opens its own box whenever it needs one, without asking its user. The box opens three ways:

- **The lemon asks for it**, or its user or parent does, naming the lemon with `--self`, `--channel` or `--session <session>:<window>` as other `brief` verbs do:

  ```bash
  lemonaid brief po-box --self         # adds `po-box: true` to your brief and opens the box now
  lemonaid brief po-box --self --off   # removes it and closes the box
  ```

- **The lemon sends PO box mail.** `tell <owner>/<lemon>` from a lemon with a brief opens the sender's own box first, so the recipient can answer.
- **Mail is held for it.** A message to a lemon with no box waits in the shared folder (see [Sending](#sending)); that lemon's watcher opens its box and delivers it.

The lemon's watcher (its push scout in the scout host, for Claude, Codex and OpenClaw lemons alike) keeps the box in step with the toggle on every pass:

- **On:** it writes `lemons/<owner>/<Lemon-ID>/lemon.md`, a card with the brief's title and `area`, and an empty `inbox/` beside it. The brief itself is not shared.
- **Running:** a card lasts two days, and the watcher renews it whenever it has less than a day left, whether or not mail arrives. A lemon whose machine stops running drops out by itself; nothing is deleted, and the card renews when its watcher runs again.
- **Off, or the brief `done`:** it removes the card and moves unread mail into the local mailbox.

The watcher never creates a shared folder: a configured folder that isn't there is skipped.

```bash
lemonaid po-box list         # address, area, title and folder of every live PO box
lemonaid po-box list --all   # expired ones too
```

## Sending

```bash
lemonaid tell sam/BlessBar "Is the release branch cut yet?"
lemonaid tell sam/lemonaid-plan-manager.BlessBar -   # the full Lemon-ID works too; - reads stdin
```

The address is the owner and either the Lemon-ID or its name half. `tell` refuses an expired card and a message over 16 KB. It prints the message ID and when the recipient's registration runs to. The `From:` line starts with the sender's owner name, and a `Reply-To:` line gives the sender's own PO box address.

A name with no owner, such as `tell BlessBar`, goes to a lemon on this machine first. When no lemon here goes by it and exactly one live PO box does, `tell` sends there and says which address it used. When several do, it lists their addresses and sends nothing.

A lemon with no card gets the message held at `requests/<owner>/<lemon>/`, under the name the sender used. When that lemon's watcher next runs it finds the held mail, opens the lemon's box and moves the mail into its inbox. A held message for a lemon that never runs waits there.

## Receiving

The lemon's watcher and `mailbox next|watch --self` read the PO box along with the local mailbox. PO box mail arrives under `[po-box]`, headed by a line saying it came from a lemon on another machine and how to reply (`lemonaid tell <its Reply-To address>`). With several shared folders, that reply is routed like any other `tell`, to the first folder where the address has a box, which may not be the folder the message came through. Anyone with access to the shared folder can write any `From:`.

Receiving copies the message, with its label, to the local mailbox's `done/`, then moves it to `inbox/read/`. A file over 16 KB or not UTF-8 text arrives as a short notice saying where it is, so it never holds up the messages behind it. The owner's lemonaid deletes messages in `read/` older than `keep_read_days` each time it receives one. Unread messages are never deleted.

Only the owner's lemonaid reads, moves or deletes anything under its own `lemons/<owner>/` and `requests/<owner>/`.

## Not yet

- A lemon with a PO box that has exited is not resumed for PO box mail; it reads the mail when it next runs.
- A lemon with no watcher running neither renews its card nor sees its PO box mail until one starts.
- `mailbox receipt` doesn't look in a PO box.
