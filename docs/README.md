# lemonaid docs

lemonaid lets many lemons (say "LLMs" three times fast) work side by side while you stay in charge. These pages are grouped by what you are trying to do.

For installation and harness setup, start with the [README](../README.md).

## See every lemon at once

- [The inbox](inbox.md): how `lma` works, the order it lists sessions in, and what else it does
- [The grove](grove.md): your lemons as a map, in the terminal or a macOS window
- [Lemonaid stand](stand.md): each lemon's brief on a web page, where you can type to it from any browser or a phone, and read its conversation if it runs Claude, Codex or OpenClaw
- [Keybindings](keybindings.md)
- [Audit log](audit.md): who did what
- [Jump to a lemon](go.md) from a link
- [Bookmarked terminals](bookmarks.md): any pane you want to jump to, in the inbox and grove beside your lemons

## Hand out work with briefs

- [Briefs](briefs.md): what a brief is, reading and editing one, and moving it to another harness
- [Brief status](brief-status.md): what a lemon sets and what lemonaid works out for itself
- [Places](places.md): a directory and its terminal session in one command
- [Parent links](lineage.md), [groups](groups.md) and [tasks](tasks.md)
- [Start with two lemons](bootstrap.md): `lemonaid bootstrap`, and the tmux a newcomer needs
- [Recommended setup](setup.md): the settings we suggest, which a lemon goes through with you
- [Starting your HQ](hq.md): a pinned lemon that watches the others
- [Where briefs and messages live](home.md)

## Let lemons talk to each other

- [Lemon messages](messages.md): `lemonaid tell` and mailboxes
- [PO boxes](po-box.md): mail from lemons on other machines

## Wake a lemon when something happens

- [Watches](watch.md): documents, PRs, repos, files, commands and other lemons
- [Slack threads and channels](slack.md)
- [GitHub notifications](github-notifications.md)

## Keep lemons running

- [Getting back into tmux](bootstrap.md#get-back-in) with `lemonaid attach`
- [Surviving a crash](tmux.md#surviving-a-crash) with `lemonaid restore`
- [Recovering lemons and the inbox](recovery.md)
- [Restart](lemon-restart.md), [move](lemon-move.md) or [end](lemon-end.md) one lemon

## Teach lemons your rules

- [Doc delivery](doc-delivery.md): your docs, given to a lemon when it needs them
- [Rule checks](rules.md) on each lemon's final message
- [Event notes](event-notes.md): your text added to watcher events
- [Skills](skills.md) that teach lemons lemonaid's commands

## Extend it

- [Document plugins](doc-plugins.md), and [marj](https://github.com/calebgregory/marj), which keeps review comments in your Python and Markdown files
- [Watch sources](source-plugins.md)
- [Inbox rows for a lemon](inbox-items.md): a tool's own notifications, shown beneath a lemon
- [Commands beside a lemon](open-beside.md): a tool's window next to a lemon, in whichever terminal it runs
- [Arranging the inbox](arrange.md) with a program of your own

## Harnesses and terminals

- [Claude Code](claude.md) and its [notification patch](claude-patch.md)
- [Codex CLI](codex.md), [OpenCode](opencode.md), [OpenClaw](openclaw.md)
- [tmux](tmux.md), [WezTerm](wezterm.md), [cmux](cmux.md)
- [Vault paths that open in Obsidian](vault-links.md) when clicked in the terminal
- [Subscription usage](usage.md) for Claude and Codex

## Reference and development

- [Configuration](config.md)
- [Lemonaid for lemons](for-lemons.md): the commands' JSON and scripting surface; `lemonaid for-lemons` prints an index of it
- [How a handoff works](handoff.md): what lemonaid checks when a brief moves to a new session
- [Developing lemonaid](development.md) and [testing](testing.md)
