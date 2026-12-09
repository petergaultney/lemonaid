# Bookmarked terminals

A bookmark puts a terminal that runs no lemon, such as a shell tailing deploy logs, in the inbox and the grove, so you can jump to it the way you jump to a lemon. Run this in the pane:

```sh
lemonaid mark "deploy logs"
```

The pane gets a row in the inbox and a place on a tree in the grove, each with its own jump key. With no name, the bookmark takes the name of its directory. Marking the same pane again renames its bookmark.

```sh
lemonaid mark --list            # every bookmark, with its channel
lemonaid mark --remove          # this terminal's bookmark
lemonaid mark --remove "deploy logs"
```

`--list`, `--remove` and a new mark take `--json`.

## What a bookmark is

- It works in a tmux pane or a cmux surface.
- Its row is never unread, and is never labeled deaf, dead or idle: it has no harness to hear from.
- In the grove it hangs on the tree of the tmux session it is in, after that tree's lemons, so the tree's letter still reaches its main lemon.
- `lemonaid tell`, briefs, restore and the other lemon commands don't apply to it.
- The [stand](stand.md) shows it grayed out with no link, since a phone can't reach a terminal on your computer.

## When it goes away

A bookmark is archived, like a lemon whose session ended, when:

- its pane or surface closes. The inbox's watcher checks every bookmark about every ten seconds.
- its [place](places.md) is tossed, at the moment the toss closes its terminals.
- its tmux server stops or restarts. A tmux bookmark records its server's process as well as its pane, so the next check archives it even when the new server gives a pane the old one's id.

When tmux or cmux can't be asked, the bookmark is kept and checked again later. To remove one by hand, use `lemonaid mark --remove`, or archive its row: `A` in the inbox, or `a` in the grove's select mode.
