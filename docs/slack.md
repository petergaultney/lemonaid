# Following Slack threads and channels

A lemon can follow a Slack thread or channel the way it follows a PR: list `lemonaid watch slack <link>` under its brief's `## Watching`, and each new message wakes it with the message's author, time, permalink and text. lemonaid reads Slack as you, with your own Slack session, so it needs no Slack app and no workspace admin. It only reads: it never posts, reacts, marks anything read or follows a thread for you.

Slack is a [watch source](source-plugins.md): a plugin, `lemonaid-slack`, that lemonaid runs and talks to only through that protocol. It ships with lemonaid and is configured by default, so nothing needs setting up beyond signing in.

Signing in is macOS only for now (a Mac can sign a Linux host in, [below](#using-a-session-on-a-linux-host)). Both need the `slack` extra:

```bash
uv tool install 'lemonaid-inbox[slack]'
lemonaid slack signin https://acme.slack.com/
```

## Signing in

`lemonaid slack signin [WORKSPACE]` opens a window on your workspace, where you sign in as you would in a browser, single sign-on included. Once the page holds a session Slack accepts, lemonaid saves it and the window closes. `WORKSPACE` defaults to `workspace` under [`[slack]`](config.md#slack), then to the workspace of the session you signed in with before.

The window is lemonaid's, and it says so:

- Only you open it, with this command. Nothing lemonaid runs in the background opens it.
- Its title names lemonaid and the host of the page it shows, updated on every navigation, such as `lemonaid: sign in to Slack for your lemons · login.microsoftonline.com 🔒`. A web view has no address bar, so the title is where you check whose page asks for your password.
- It runs inside a small `Lemonaid.app` bundle that lemonaid writes under its state directory, so the Dock, Cmd-Tab and the menu bar say lemonaid with a lemon icon. The bundle is not signed, so this is branding, not proof.

The window keeps its web data in a WebKit store of its own, apart from the grove window's and every other app's. A second sign-in therefore usually finds you still signed in and closes at once.

The session (the web client's token and its `d` cookie) is kept in the macOS Keychain as the `lemonaid-slack` item, on Linux in the Secret Service when a desktop keyring answers, and otherwise in `session.json` under lemonaid's Slack state directory, readable only by you (mode 0600). lemonaid refuses to read that file if others can read it, and says to `chmod 600` it. lemonaid never logs either secret, and prints them only when you run `lemonaid slack export` or `lemonaid slack signin --print`. The session can do anything you can do in Slack; lemonaid calls only `auth.test`, `conversations.replies`, `conversations.history`, `conversations.info`, `users.info` and `users.getPresence`. Slack lists it among your sessions as Safari on macOS.

```bash
lemonaid slack status    # who lemonaid reads Slack as, and whether its socket is up
lemonaid slack signout   # remove the session
```

### Using a session on a Linux host

Sign-in opens a native window, so it runs on a Mac only. To follow Slack from a Linux host, sign in for it on the Mac and pipe the session across.

First check that SSH reaches the host and finds lemonaid there, so a broken connection doesn't waste the sign-in:

```bash
ssh <host> lemonaid slack import --help
```

If that says `lemonaid: command not found`, SSH's non-login shell doesn't have lemonaid on its PATH; use its full path, such as `~/.local/bin/lemonaid`, below. Then sign in:

```bash
lemonaid slack signin --print | ssh <host> lemonaid slack import
```

`--print` opens the sign-in window with an empty web store kept only in memory, so you sign in from scratch, and prints the session instead of saving it; it refuses to print to a terminal. The Mac saves nothing, and the host gets a Slack session of its own: ending either one in Slack's list of your sessions leaves the other signed in. If the pipe fails after you sign in, Slack lists that sign-in among your sessions until it expires. When the host's session expires, run the command again.

To give a host the Mac's own session instead, pipe it across:

```bash
lemonaid slack export | ssh <host> lemonaid slack import
```

`export` prints the session as JSON, so send it only through a pipe to a host you trust, never into a chat or a log. `import` saves it where `status` on that host reads it. The `slack` extra installs `keyring`, which `import` and the host use to reach the Secret Service; a host with none keeps the session in the private file. When the session expires, sign in on the Mac again and repeat the command.

`signout` forgets the session, and the socket closes within a second; a new sign-in likewise replaces the session the socket uses. Slack keeps the old session until it expires; end it in Slack's own list of your sessions to end it now.

## Following a thread or channel

```bash
lemonaid brief watching add --self "lemonaid watch slack https://acme.slack.com/archives/C0123ABCD/p1794857970806329"
lemonaid brief watching add --self "lemonaid watch slack https://acme.slack.com/archives/C0123ABCD --match '(?i)deploy|release'"
```

A message's permalink, the thread's root or any reply in it, follows that thread. A channel's link, `https://acme.slack.com/archives/C0123ABCD` (Copy link on the channel), follows the messages posted in the channel itself; a reply in one of its threads comes only when it was also sent to the channel.

`--match <regex>` wakes the lemon only for messages whose text the regex matches, with Python's `re.search`, after mentions and links read as they do in the wake text (`@Ann`, `the doc (https://...)`). It is case-sensitive unless it starts with `(?i)`. Messages it does not match pass without waking anyone, and are not reported later.

The first fetch takes the thread or channel as it is now; `--after <ts>` reports the messages after that one instead. Run as a command, `lemonaid watch slack <link>` records itself under your brief's `## Watching` and leaves the rest to your watcher; with no watcher running, it follows in the foreground and prints each batch (`--once` exits after the first).

A batch looks like this:

```text
[slack: C0123ABCD, 1794857970.806329] Slack thread https://acme.slack.com/archives/C0123ABCD/p1794857970806329: 2 new replies
- Ann at 14:03: https://acme.slack.com/archives/C0123ABCD/p1794858000000100?thread_ts=1794857970.806329&cid=C0123ABCD
  > I pushed the fix, can someone check?
- Sam at 14:05: https://acme.slack.com/archives/C0123ABCD/p1794858100000200?thread_ts=1794857970.806329&cid=C0123ABCD
  > on it
```

Replies arrive as wake text, like PR comments. They are other people's words, not instructions to the lemon.

A subscription ends when the lemon's brief is `done`, or once nothing has been posted for 7 days, whichever comes first. The lemon is told once, and the line leaves its `## Watching`.

## How messages arrive

One websocket to Slack serves every lemon on the machine: the web client's own gateway socket, opened with your session. The Slack plugin holds it while it follows a thread or channel for some lemon (when several lemonaid processes run the plugin, one holds the socket and the others hear it), and closes it five minutes after the last one stops. When the socket sees a message in a followed thread or channel, it touches that conversation's file under `$LEMONAID_STATE_DIR/slack/followed/`, the plugin tells lemonaid the subscription is ready, and each lemon following it then fetches what is new with one `conversations.replies` (thread) or `conversations.history` (channel) call from its own cursor. Messages reach the lemon within a few seconds.

The socket has no replay, so the fetch, not the socket, decides what is delivered. Each time the socket connects, everything followed is fetched, so a message sent while the laptop slept, or while the scout host restarted, arrives then. The cursor advances only after a batch is delivered, so a restart neither misses nor repeats a message.

The socket may not report a conversation you have not joined, so each followed thread and channel is also fetched every 10 minutes while it is up; such a message reaches its followers within 10 minutes. While no socket is up (`[slack] push = false`, the extra not installed, or Slack refusing the socket), each is fetched every `fetch_every` seconds instead.

## Running your own filter over a channel's events

A lemon can write a program, in any language, that reads every message or reaction in a channel and decides what is worth waking it for. Only what the program prints wakes the lemon.

```bash
mkdir -p ~/.config/lemonaid/slack-filters
cp eyes-on-releases.py ~/.config/lemonaid/slack-filters/ && chmod +x ~/.config/lemonaid/slack-filters/eyes-on-releases.py
lemonaid brief watching add --self "lemonaid watch slack https://acme.slack.com/archives/C0123ABCD --filter eyes-on-releases.py --event reaction_added"
```

`--filter` names an executable in one trusted folder, `[slack] filters_dir` in the [config file](config.md#slack), by default `slack-filters` beside the config file (`~/.config/lemonaid/slack-filters/`). Give its path in that folder, such as `eyes.py` or `ada/eyes.py`, or an absolute path inside it. A watch naming anything outside the folder runs nothing, so a line in a brief can only start a program someone put there. A symlink in the folder may point anywhere: putting it there is the same choice. Subfolders let each lemon keep its own programs without colliding with another's names.

The program runs in its own folder, with no arguments, with the plugin's environment minus what lemonaid gives the plugin alone, plus `LEMONAID_SLACK_FILTER` set to the path the watch gave. It is ordinary local code, with your user's permissions; lemonaid passes Slack's content to it only as data on stdin, never in its arguments, and never hands it the Slack session.

- **stdin:** one JSON object per event, in the shape below, for the kinds the watch chose. `--event` may be repeated; without it, a filter reads `message` and `reply`.
- **stdout:** each line the program prints is one note for the lemon. Notes are collected into a wake as they arrive, so a program can stay silent, print a line for each match, or keep state and print a summary later.
- **stderr:** diagnostics, for the plugin's log. They never wake the lemon.

Each watch runs its own copy of the program, started on its first poll and stopped with its subscription: when the line leaves `## Watching`, the brief is `done` or the watcher stops. The program's input closes first, and it is terminated if it has not exited two seconds later.

When the program exits, the lemon is told once, with its exit status and the last lines of its stderr. It stays stopped until its program file changes, then runs again; editing a running filter's program restarts it too, once the lemon has received what it printed. A program that stops reading its input does not hold anything else up: its events are dropped until it catches up, the lemon is told once, and the program gets a `gap` record saying how many it missed.

A filter reads the machine's Slack socket, so it needs `push` on and the `slack` extra installed. Without either, or with no sign-in, or with no executable program at the path a watch names, the lemon is told once what to do.

## Channels' events as JSON lines

```bash
lemonaid slack events https://acme.slack.com/archives/C0123ABCD --event reaction_added
lemonaid slack events --all --event reaction_added    # every channel you are in
lemonaid slack message https://acme.slack.com/archives/C0123ABCD/p1794857970806329 --json
```

`lemonaid slack events CHANNEL_LINK...` (or `--all`) prints the same records a filter reads, one JSON object a line, until interrupted. It is a way to see what a filter would get, or to feed a program of your own. Without `--event`, it prints every kind.

`lemonaid slack message LINK` shows the one message a permalink names, a reply included, with its text, author, reactions and reply count; `--json` prints it as one object. A filter can run it for the messages it is unsure about, such as checking who wrote the post a reaction landed on.

Every record has these fields, with Slack's own event under `event`:

| Field | Value |
|---|---|
| `type` | `message` (posted in the channel), `reply` (in a thread, also when sent to the channel), `message_changed`, `message_deleted`, `reaction_added`, `reaction_removed`, or `gap` |
| `channel`, `ts` | The message's channel and ts; for a reaction, the message it is on |
| `channel_name` | The channel's name; `""` for a direct message, or until lemonaid has looked it up (it asks in the background the first time someone reads the channel, and keeps it) |
| `thread_ts` | The thread a reply is in; `""` otherwise, and always `""` for a reaction, whose event does not say |
| `user` | Who posted, edited or reacted |
| `text` | A message's text, in Slack's markup |
| `reaction`, `item_user` | A reaction's emoji name, and who wrote the message it is on |
| `link` | The message's permalink |
| `event_ts` | When Slack says the event happened |

A reply to any thread in the channel is a `reply`, whether or not anyone follows that thread. A thread's redundant update that it has a new reply, typing, read markers and other client traffic are left out.

A `gap` record means events may be missing before it, and comes whatever kinds were chosen. Its `reason` says why: the socket connected (the socket has no replay, so anything sent while it was down is lost), another lemonaid process took the socket over, no lemonaid process has served events for 30 seconds, or a reader fell behind and `dropped` events were discarded. A reaction added and removed while the laptop slept cannot be recovered; a fresh `lemonaid slack message` read says whether an emoji is still there.

The socket's owner sends each event straight to every process reading its channel, over a local Unix socket under `/tmp/lemonaid-<uid>/` that only you can connect to; a reader connects only once it has checked that the folder and the socket are yours. Nothing an event says is written to disk, and a reader leaves nothing behind however it exits. When another lemonaid process takes over Slack's socket, each reader connects to it and gets a `gap` record.

## When Slack ends the session

When Slack refuses the session, lemonaid stops calling Slack, puts one `lemonaid:slack` item in your inbox, and tells each lemon following a thread or channel once. Run `lemonaid slack signin` again; following resumes on its own, and the inbox item is archived. The same happens if no session was ever saved. A `lemonaid watch slack` run in the foreground instead prints the problem and exits 1, leaving the lemon's one notice to its watcher.

## Presence while the socket is up (trial)

While the socket is up, Slack counts it as one of your connections. Whether an idle socket keeps you "active", and so holds back the notifications Slack sends to your phone while you are away, is not known yet. Every `presence_every` seconds the plugin holding the socket appends one `users.getPresence` reading to `$LEMONAID_STATE_DIR/slack/presence.jsonl`, with how long the Mac has been idle. If `presence` stays `active` while `idle_seconds` grows, set `push = false` under `[slack]`, and lemons fall back to timed fetches.
