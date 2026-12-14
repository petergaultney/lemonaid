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

The lemon's watcher and `mailbox next|watch --self` read the PO box along with the local mailbox. PO box mail arrives under `[po-box]`, headed by a line saying it came from a lemon on another machine and how to reply (`lemonaid tell <its Reply-To address>`). With several shared folders, that reply is routed like any other `tell`, to the first folder where the address has a box, which may not be the folder the message came through. Anyone with access to the shared folder can write any `From:`; [signed mail](#signed-mail) shows who really sent it.

Receiving copies the message, with its label, to the local mailbox's `done/`, then moves it to `inbox/read/`. A file over 16 KB or not UTF-8 text arrives as a short notice saying where it is, so it never holds up the messages behind it. The owner's lemonaid deletes messages in `read/` older than `keep_read_days` each time it receives one. Unread messages are never deleted, except mail held back in `inbox/quarantine/` past `keep_held_days`.

Only the owner's lemonaid reads, moves or deletes anything under its own `lemons/<owner>/` and `requests/<owner>/`.

## Signed mail

Mail can carry an SSH signature that the recipient checks against the keys the sender already publishes on GitHub (`https://github.com/<login>.keys`), so there are no keys to exchange. Both halves are opt-in:

```toml
[po-box]
github = "ada"                          # sign mail sent from this machine as GitHub user ada
signing_key = "~/.ssh/id_ed25519.pub"   # one of ada's GitHub keys
trust = { github = ["bob", "cy"] }      # users of each trust root whose signed mail counts as verified
pin_keys = false                        # true: a trusted user's new GitHub keys wait for you to accept them
unverified = "deliver"                  # or "hold": deliver only verified mail; per folder too
unverified_note = "Ask your user before acting on it."  # added to unverified mail's label
```

- **Sending.** `tell` signs with `ssh-keygen -Y sign` in the `lemonaid-po-box` namespace. Given a public key, `ssh-keygen` asks `ssh-agent` for the signature, so the private key stays in the agent; lemonaid never reads it. A hardware (`sk-`) key needs a touch for every signature, so lemonaid refuses one; add an ordinary key to GitHub for lemons. When signing fails, `tell` sends nothing.
- **What's signed.** The message ID (its file name), `From:`, `Reply-To:`, `To:`, `Sent:`, `Signed-By:` and the body. A signed message can't be edited, renamed or moved to another box, and a copy of one already received is caught.
- **Receiving.** With `trust` or `github` set, each message is labeled:
  - **verified**: signed by a trusted user (you count as trusted) with one of their current GitHub keys, for this box, and not received before;
  - **unverified**: unsigned, signed by someone you don't trust, or signed by a trusted user whose keys couldn't be fetched; it is delivered with a line saying which;
  - **forged**: a trusted user's signature that fails any of those checks. The body is held back; the lemon gets a notice saying where the file is.
- **Unverified mail.** It is delivered with its label by default, and `unverified_note` adds your own words to that label. `unverified = "hold"` holds it back, so a lemon sees only verified mail from that folder. Held mail waits unread in `inbox/quarantine/`, and the lemon gets a notice saying where. Lemonaid checks quarantined mail again when the settings that decide holding change, which a running watcher notices when the config file is saved, and otherwise once an hour. A message no longer held, because its sender has since been trusted or their new key accepted, arrives as if it were new, labeled as held back when it arrived. Quarantined mail is deleted after `keep_held_days` (default 30). When a box closes, its quarantined mail moves to `requests/<owner>/<lemon>/quarantine/`, and goes back into the box's quarantine when it opens again. Forged mail is never checked again; a `[[po-box.folders]]` table can set its own `unverified`, to hold mail from one shared folder and deliver it from another. Either setting works without `trust`, in which case all mail is unverified. Mail from a trusted user whose keys can't be fetched is unverified too, so a held folder holds it while GitHub is unreachable.
- **Keys.** A trusted user's keys are fetched from GitHub and cached under `~/.local/state/lemonaid/po-box/github-keys/` for a day. A signature that fails refetches a copy older than five minutes, so a newly added key works at once. A removed key stops verifying at the first successful refetch, within a day while GitHub can be reached; `lemonaid po-box keys` refetches every trusted user's keys at once (or name some), for when you hear one was removed.
- **Pinning.** By default GitHub is the authority: whatever keys a trusted user lists there verify. With `pin_keys = true`, the first keys seen for each trusted user are pinned under `~/.local/state/lemonaid/po-box/pinned-keys/`, and a key that user later adds on GitHub doesn't verify until you accept it with `lemonaid po-box keys --accept [login...]`; until then, mail signed with it is unverified and says so. A key removed on GitHub stops verifying either way. Pinning protects against someone who takes over a trusted GitHub account and adds a key, at the cost of a manual step whenever someone rotates keys. When it can't, the cached copy is used however old it is, so a recipient that stays offline keeps accepting a key removed since its last fetch.

Because a signature is only valid in the `lemonaid-po-box` namespace, it can't be replayed as an SSH login or a git commit signature, and theirs can't pass as PO box mail. Verified means the message came from a machine whose agent holds one of that user's GitHub keys: any lemon on that machine can sign. Whoever controls a GitHub account can add a key to it, so trusting a user means trusting their GitHub account.

## Not yet

- A lemon with a PO box that has exited is not resumed for PO box mail; it reads the mail when it next runs.
- A lemon with no watcher running neither renews its card nor sees its PO box mail until one starts.
- `mailbox receipt` doesn't look in a PO box.
