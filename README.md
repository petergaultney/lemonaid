# 🍋🥤 lemonaid

lemonaid lets many lemons (say "LLMs" three times fast) work side by side while you stay in charge.

It works with Claude Code, Codex CLI, OpenCode and OpenClaw, which these docs call harnesses. You follow and talk to your lemons from tmux, WezTerm or cmux, or from any browser, your phone included.

<img width="900" alt="The lemonaid inbox as a left sidebar, a card per session, beside a Claude Code session" src="docs/images/inbox-left.png" />

## See every lemon at once

The [`lma` inbox](docs/inbox.md) lists your lemons, puts the ones that need you first, and jumps you to a lemon's pane with one key ([keybindings](docs/keybindings.md)). In tmux it can sit in a [sidebar](docs/tmux.md#follow-mode) that follows you from window to window, so you never have to go looking for it.

A terminal that runs no lemon, such as a shell tailing logs, can join them: [`lemonaid mark`](docs/bookmarks.md) bookmarks it, and the inbox and grove jump to it like a lemon.

Finished sessions stay searchable, and you can resume them later. An [audit log](docs/audit.md) records who changed whose brief, place or session.

[The grove](docs/grove.md) draws the same lemons as a map that doesn't rearrange itself, so you find a lemon by where it lives. It opens in the terminal or in a native macOS window.

<img width="900" alt="The grove in its native window on macOS: four blocks of trees around a packhouse, each tree tagged with its session and a status color" src="docs/images/grove-window.png" />

[`lemonaid stand serve`](docs/stand.md) puts the grove on a web page as well. Each lemon gets a page there with its brief and a box to type to it and attach files, and Claude, Codex and OpenClaw lemons show their conversation there too. A lemon can also build you [pages](docs/pages.md): web apps, such as an interactive chart, a dashboard, a tool, or a form that answers the lemon, shown where its brief is. You can select text on any page and comment on it, and the lemon answers there.

[Connect another machine's grove](docs/grove.md#lemons-on-other-groves), and searching the inbox or the grove finds its lemons as well, and shows where each one lives there. Keep the ones you want in your own groups, or follow a tree or block of them.

On a phone, the page installs as an app, with push notifications when a lemon needs you.

A Codex lemon can also run on [Codex's shared daemon](docs/codex.md#lemons-on-codexs-shared-daemon), so you can reply to it from the Codex app while lemonaid still knows which pane it is in.

## Hand out work with briefs

A [brief](docs/briefs.md) is a Markdown file that says what one lemon is doing. Its [Status](docs/brief-status.md) tells you whose move it is, and its Needs section says what the lemon wants from you. The inbox shows both on the lemon's card.

A lemon can write a brief for another lemon, start it in a fresh directory and terminal (a [place](docs/places.md)), and become its [parent](docs/lineage.md). [Groups](docs/groups.md) gather related lemons, and [tasks](docs/tasks.md) record who owes the next move. An [HQ lemon](docs/hq.md) can coordinate the rest.

## Let lemons talk to each other

[`lemonaid tell`](docs/messages.md) sends a lemon a Markdown message, by name. It tells you at once whether the recipient will read it, and can wake a lemon that has finished.

A [PO box](docs/po-box.md) lets lemons on a teammate's machine reach yours, with mail optionally signed and checked against senders' GitHub SSH keys.

## Wake a lemon when something happens

A lemon that is waiting doesn't spend tokens polling. Lemonaid [watches](docs/watch.md) on its behalf, and wakes it when what it waits for happens:

- a comment on a PR or a document
- a failed CI run
- a [Slack](docs/slack.md) message, or whatever a lemon's own filter program picks out of a channel's messages and reactions
- a changed file
- a command that exits
- a child lemon that finishes

A lemon lists what it waits for in its brief, and one watcher per lemon gathers it all. A lemon can also keep your [GitHub notifications](docs/github-notifications.md) triaged.

## Keep lemons running

After a crash or a reboot, [`lemonaid restore`](docs/tmux.md#surviving-a-crash) rebuilds your tmux sessions and restarts the lemons in them, most recently active first. [`lemonaid attach`](docs/bootstrap.md#get-back-in) asks whether to do that, then opens tmux; it is also how to get back after closing the terminal. The [recovery guide](docs/recovery.md) shows how to find the lemons that still need help, and how to repair the inbox by hand.

You can also [restart](docs/lemon-restart.md), [move](docs/lemon-move.md) or [end](docs/lemon-end.md) a single lemon, or [hand its work to a different harness](docs/briefs.md#moving-a-brief-to-another-harness), and keep its brief and mail.

## Teach lemons your rules

Lemonaid can [hand each lemon your docs](docs/doc-delivery.md) when it starts, and again when it is about to do what a doc governs.

It can also:

- [check each lemon's final message](docs/rules.md) against your rules
- [add your instructions](docs/event-notes.md) to the events its watcher delivers
- install [skills](docs/skills.md) that teach lemons lemonaid's own commands

## Extend it

Plugins are plain programs that talk to lemonaid over a small protocol, so you can write one in any language.

- A [document plugin](docs/doc-plugins.md) teaches watchers a comment format. [marj](https://github.com/calebgregory/marj) is one, and keeps review comments inside your Python and Markdown files.
- A [watch source](docs/source-plugins.md) lets a lemon follow something new, as Slack does.
- An [arranger](docs/arrange.md) reorders the inbox.
- A tool acting for a lemon can [run a command beside it](docs/open-beside.md) and bring a pane forward, whichever terminal the lemon is in. marj uses this to open a file next to the lemon that wrote in it.

## Installation

```bash
uv tool install lemonaid-inbox
```

The package on PyPI is `lemonaid-inbox`, because `lemonaid` there is an
unrelated project. The commands are still `lemonaid` and `lma`.

After installing or upgrading, install lemonaid's skills for Claude Code and Codex:

```bash
lemonaid skills install
```

`lma` also refreshes skills you've installed when it starts after an upgrade, but a fresh
install needs the command once. See [Skills](docs/skills.md).

In tmux, add the [keys that work from any pane](docs/tmux.md#keys-that-work-from-any-pane), such as the grove or the inbox on `prefix` and a letter. A lemon can set them up with you.

To run from a checkout instead:

```bash
git clone https://github.com/petergaultney/lemonaid.git
cd lemonaid

# Install globally with uv, then install the skills
uv tool install --editable .
lemonaid skills install

# For development
uv sync
uv run pre-commit install
```

An install made before the rename is a uv tool named
`lemonaid`, which holds the same commands. Remove it once with
`uv tool uninstall lemonaid` before either install above.

On macOS, check the [tmux server setup](docs/tmux.md#tmux-server-setup) before
using follow mode, especially the file-descriptor limit and window options.

## 🍋 Integrations

Each harness needs a hook or plugin that tells lemonaid when a session stops or needs you. Setup is on each one's page:

- [Claude Code](docs/claude.md), and its optional [binary patch](docs/claude-patch.md) for faster notifications
- [Codex CLI](docs/codex.md)
- [OpenCode](docs/opencode.md)
- [OpenClaw](docs/openclaw.md)

## Terminal Setup

- **`tmux`** (3.0 or later; follow mode needs 3.6): See [docs/tmux.md](docs/tmux.md) for pane switching, back navigation, session shapes, and window colors
- **WezTerm**: See [docs/wezterm.md](docs/wezterm.md) for workspace/pane switching setup
- **cmux**: Switching to a session's workspace and surface, and resuming a dead one, needs no cmux configuration; see [docs/cmux.md](docs/cmux.md#setup) for the hooks and for running `lma` in the Dock

## First run

With Claude Code and tmux, run `lemonaid bootstrap` once. It starts two lemons: an HQ that keeps track of the others, and one that sets lemonaid up with you. [Start with two lemons](docs/bootstrap.md) walks through it.

To set it up by hand instead, run `lma`, then start a lemon in any harness you set up and give it a prompt. Its session appears in the inbox; select it and press `Enter` to jump to it. The [inbox guide](docs/inbox.md) has the rest of the keys.

## Where to go next

- [All the docs, by purpose](docs/README.md)
- [Configuration reference](docs/config.md): `~/.config/lemonaid/config.toml`
- [Lemonaid for lemons](docs/for-lemons.md): the commands and JSON output lemons use. `lemonaid for-lemons` prints its index from any install, and `lemonaid for-lemons <topic>` one topic.
- [Developing lemonaid](docs/development.md) and [testing](docs/testing.md), including the watcher-isolation rule to read before touching the test suite
