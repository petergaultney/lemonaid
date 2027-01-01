# The grove

![The grove: four blocks of trees around a packhouse, each tree tagged with its session and a status color](images/grove-overview.png)

Zoomed into a block, each tree lists its lemons:

![One block of the grove zoomed in, each tree beside a card for its lemons](images/grove-block.png)

The grove is a map of your lemons that keeps each one in the same place, so you can find a lemon by where it lives instead of scanning a list whose order changes with every status. Press `Space` in `lma` to open it, and `Space` again to close it. Clicking the attention bar at the top of the inbox or of the brief view opens it the same way, unless `grove` is unset in `[tui.keybindings]`. In tmux, from the sidebar or any pane too small for a map, it opens in a popup that fills the window instead, unless you set a margin (`popup_margin` in `[tmux-session]`). To open that popup from anywhere, bind a tmux key by adding what this prints to your tmux.conf:

```sh
lemonaid tmux popup grove --binding Space --title ' lemon grove '
```

This replaces tmux's default `prefix Space` (`next-layout`). Choosing a lemon in the popup switches the window you opened it over to that lemon and closes the popup.

A lemon whose recorded tmux pane is missing or cannot be verified shows an `x` and a `no jump` label, while keeping its brief status color. Select it or find it with `/` to see why the jump is unavailable. A lemon lost with its tmux server says to run `lemonaid restore` to bring it back, or `lemonaid restore dismiss <channel>` to clear it. Its blocked request stays visible even after its terminal has gone; use the inbox to inspect its brief and resume it when appropriate.

The popup is lemonaid's fast tmux popup, which any app can use: the grove keeps running in a hidden tmux session named `_lma_grove`, as the scratch pane's inbox lives in `_lma_scratch`, and the popup shows that session, already drawn. `lma` starts it in the background when it opens inside tmux, and one from an older install is replaced. There is one grove, so opening it on one client closes it on any other, and a choice always switches the client it shows on. See [tmux.md](tmux.md#fast-popups).

- **A group is a block:** a patch of ground with its own color, outline, texture and signpost.
- **A tree is a terminal workspace** (a tmux session or a WezTerm workspace; for lemons outside both, their directory). An author and its reviewer share a tree, and a lemon that runs elsewhere can be [grafted onto another lemon's tree](#grafting-a-lemon-onto-another-tree). Its tag shows the name given to its main lemon, in the inbox or with `inbox rename`, and otherwise its session's name (except in the packhouse, where a bay holding one lemon shows that lemon's name, as the inbox does, since tmux's own session names like `22` say nothing), after the main lemon's emoji (`inbox emoji`). A `▐` just left of the tag means the main lemon is pinned.
- **Lemons hang on their tree,** colored by brief status: the inbox's yellow for `blocked`, green for `merge`, brown for `outside`, red for `alert`, teal for `running`, blue (hollow) for `done`, grey otherwise. A lemon mid-turn gently dims and brightens over 4.5 seconds (`grove_pulse_seconds` in `[tui]`), in 64 steps, staying visible throughout, and its tree's tag pulses with it. Idle lemons are dimmed but never hidden: the grove shows hidden and folded lemons too, so nothing moves out of its spot.
- **The lead tree** (the group's lead, as the inbox works it out) stands nearest the grove's middle (the packhouse, when it's on), flies a pennant in its block's color, and has a crown (`♛`, as in the inbox) and the letter `l`, and its lead lemon comes first on it, unless a graft put the lead there. HQ, the lead of the lemons in no group, gets `l` in block `0`.
- **The lemons in no group** are block `0`, HQ among them: an ordinary block signed `0 NO GROUP`, at the grove's middle where the roads meet. With `grove_packhouse = true` under `[tui]` they stand in **the packhouse** there instead, each session as a bay, which reads more easily once there are many of them. Turning it on or off keeps both layouts, so turning it back restores the packhouse, its bays and block 0's trees where they were.
- **Numbering from 1:** with `grove_first_block = 1` under `[tui]`, the lemons in no group (or the packhouse) are block `1` and the groups are numbered from `2`. Every key that names a block follows, in the inbox too. This page says block `0` either way.
- **A home group** shares block `0` with the lemons in no group, under its own name and color, and its lead leads block 0. It suits a group that stands in for the packhouse, such as a main lemon's. Set it with `lemonaid grove home <group>` (`""` for none) or a block's menu in the window. The other blocks keep [the numbers they were given](#places-that-stay-put).
- **Roads and a stream** are landmarks: laid once, saved with the layout, and drawn in the gaps between blocks. No block but block 0 or the packhouse stands on them. A road crosses the stream on a bridge.

## Kinds of tree

The grove grows lemon trees. It can grow Christmas trees instead, with your lemons as ornaments. Choose with `grove_trees` under `[tui]` in the [config](config.md):

```toml
[tui]
grove_trees = "christmas"          # a mix of conifers, each tree one species
# grove_trees = ["fir", "pine"]    # each tree one of these two
```

The kinds are `citrus`, `fir`, `spruce`, `pine`, `cypress` and `cedar`, and `christmas` is a mix of the last five. With several, each tree keeps its species as others come and go. Every view of the grove follows an edit within a few seconds, without a restart.

A kind changes only how a tree looks. No tree moves, and a lemon's color, its pulse mid-turn, its hollow center when `done` and its `x` when it can't be jumped to mean the same on every kind.

### Adding a kind

A kind is one `Kind` value (`src/lemonaid/grove/kinds/kind.py`), which the terminal grove and the window both draw from: the crown's outline, its colors, and how a lemon looks on it. An outline also gives its bare tree: a snapped trunk with broken boughs that long. Write it, as `conifers.py` beside it does, and add it to `KINDS` in `choosing.py`. The drawing and layout code need no change.

## The title bar

The title row opens with the grove's name in its color ([naming the grove](#naming-the-grove)), or `LEMON GROVE` in lemon yellow without them. Then it shows how many lemons there are, then the attention bar: the same status chips as the inbox (`?4 N1 m3 r13 d1`), with each status in its own fixed slot so a chip stays put when another appears or goes. Lemons whose brief has no status that has a chip are counted together as `○n`.

On a narrow screen the key hints give way first, a hint at a time from the left, then the whole bar if it still can't sit beside the lemon count.

### Naming the grove

Give the grove a name and a color to tell it from your other groves: click the lemonaid logo, choose *Add or edit groves*, and *edit* the *this grove* row. From the grove's own machine, in the grove window or a browser at `localhost` or `127.0.0.1`, that names the grove for everyone: the stand's pages on every device, the grove window, the inbox's header and the terminal grove's title row all show it within about ten seconds, open pages included. The name lives in the grove's database, so two groves run from one machine, each with its own database, keep their own names.

From another machine, a browser's *edit* names the grove for that browser alone, over the name the grove's own machine gave it. `stand serve --name` and `--color` name a grove that has no name or color yet.

## Keys

| Keys | What they do |
|------|--------------|
| a digit | Zoom into that block. The inbox shows each lemon's key on its row, and typing one there jumps the same way. While you type, the inbox lists only that block, every lemon in it even in attention mode, grouped by tree as the grove lists them (a tree's main lemon with its reviewers right below it), and marks the lemons of the tree you've reached (`5.e`) with `▸`; `esc` or `backspace` returns the inbox as it was. A group keeps its block's number (see [Places that stay put](#places-that-stay-put)); lemons in no group are `0`. A second digit reaches block 10 and up (`1` `0`). |
| a letter | Jump to the first lemon on that tree, its main lemon, however many lemons join it. `l` is the lead tree. |
| a comma, then a letter | A tree past the 24th in a block has no single letter left, so its letter is a comma and a letter: `,a` to `,z` (no `,q`). A block keys 49 trees besides its lead this way; a 50th has no key. Typing `,` waits for the letter, and `esc` or `backspace` backs out. The comma is a fixed prefix; the grove does not check whether you bound it to something else. Its other lemons are a dot first, as `.,a1`. |
| a dot, a letter, then a number | Another lemon on that tree: the number counts from the first, so `.s1` is the second lemon, such as a reviewer, and `.s2` the third. Past `.s9` they are `0` and a letter (`.s0a` is the eleventh). `.s` on its own waits for the number; `esc` or `backspace` backs out. A tree's main lemon is always first: a lemon grafted onto the tree comes after the tree's own, then a lemon whose brief is hidden (a reviewer's) comes after one whose brief isn't, then a lemon comes after its parent (as `lemonaid lemon parent` records it) on the same tree, then the lower window, then the older lemon. |
| arrows | Pan the grove when it is too big for the screen, 2 columns or 1 row at a time (`grove_pan_columns` and `grove_pan_rows` in `[tui]`); it shrinks to fit only so far, so its trees stay readable. |
| `Shift` and an arrow | Move the view a whole screen that way. |
| `Shift` and a digit | Jump to a screen-sized part of the grove around the grove's middle: `1` north, then clockwise to `8` north-west (`!@#$%^&*` on a US keyboard). `Shift`+`0` or `Home` centers the grove's middle. `Alt` and a digit does the same on any keyboard. The grove opens where you left it. |
| `/` | Search Brief-IDs, then sessions and names. Blocks without a match fade; when every match is in one block, the grove zooms to it. `↑`/`↓` choose, `enter` jumps. Lemons on [connected groves](#lemons-on-other-groves) are listed below. |
| `esc` | Back out one step: out of a tree, out of a block, out of the grove. |
| `backspace` | Clear the part of a key typed after the block's digit (`.s1`), then zoom back out to the whole grove, then close the grove as `esc` does. It closes the grove only after a pause: once a Backspace has cleared something, each Backspace that follows within 0.6 seconds of the one before does nothing, so a held or double-tapped Backspace stops at the whole grove. In the inbox, it clears what was typed so far and closes the key bar, which, like the grove's prompt line, shows the typed key in its block's color. |
| `Tab` | Enter [select mode](#select-mode), where keys choose a lemon or a tree without jumping, show its card, and rename, snooze, archive, pin, move or recolor it. |
| `q` | Close the grove at once, from anywhere but where you're typing, a search or an edit's dialog, which take it as text: `lma` returns to the inbox and the popup hides. |
| `Q` | Quit the process the grove runs in (`lma`, or the popup's resident, which the next opening starts afresh); it too is text in a search or a dialog. |
| `Space` | Close the grove from anywhere in it, except while typing a search. |
| `?` | List every key for the view you're in, the grove or a block. Any key closes the list. |
| `U` | Show usage for each limit window over the grove, as in the inbox (`usage_view` in `[tui.keybindings]`); `U`, `q`, `Escape` or `Backspace` closes it. It is text in a search, and a letter after a dot. |
| hold `;` | In a block, show each lemon's PR numbers and branch (or directory) where its name was, its model where its Brief-ID was, and its context use where how long since it reported was. In the grove view, each tree's tag shows how many of its lemons are mid-turn of how many, its fullest context and how long since its latest report (`1/3 · 88% · 4m`) in place of its name. Let go to see names again. See `grove_flip` in [config.md](config.md) for a key that toggles instead, or a different key. |

So `2c` always means the same tree and its main lemon, `2C2` its second lemon, and `2C3` the third. In the grove view each tag shows its tree's whole key, as `2c`; zoomed into a block, just the letter. A click on a block zooms into it, and a click on a tree acts like its letter. Clicking a linked PR number opens it in your browser without switching lemons; this works in the block's flipped list and in select mode's card. Terminal modifier-click links remain available.

Zoomed into a block, each tree lists its lemons by session name, with their Brief-ID and how long since each reported (`4m`). A status that asks for you (`blocked`, `alert`, `merge`, `approve`) is named beside the session as well; every status colors the lemon's key. Each lemon's emoji follows its key, and a pinned lemon's row has a `▐` in the list's left border. A list is 30% of the screen's width, from 54 to 72 columns; the extra goes to the session name. Each list sits at its own tree: it hangs from the tree's tag, so the tag is its title, else it goes above the crown, else right of it. Its title is the tree's tag followed by the place key, so a list reads as its tree's even where a crowded block makes lists overlap.

Change the key with `grove` in `[tui.keybindings]`.

## Select mode

Select mode is for looking at a lemon, or changing it, without jumping to it. `Tab` enters it (`grove_select_key` in `[tui]`), and the screen's edges and its title and prompt bars turn yellow while it's on. `esc`, or `Tab` again, leaves it. While it's on, each tree's tag in a block shows `$` before its letter, as `$s`, and each packhouse bay's title does too: that's what chooses the whole tree.

| Keys | What they choose or do |
|------|------------------------|
| a digit | That block, as in jump mode. |
| a letter | The first lemon on that tree. `l` is the lead tree. |
| a dot, a letter, a place | Another lemon on that tree, as `.s1`; past nine, `0` and a letter. |
| `$`, a letter | The whole tree, to edit every lemon on it at once, or to move it. |
| `,` before a letter | A tree past the 25th, as `,a`, `.,a1` or `$,a`. |
| `↑`, `↓` | With a lemon chosen, the next or previous lemon on its tree. |
| arrows | With a whole tree chosen, move it a step within its block, or five with `Shift`. A step onto another tree hops past it to the next spot that's clear; a step it can't take at all flashes the tree red and leaves it where it was. The move is saved once the arrows stop, or at the next other key. The packhouse's bays don't move. |
| `r`, `s`, `a`, `p`, `g`, `t`, `c` | With a tree or a lemon chosen: rename, snooze, archive, pin or unpin, move to another group, [graft onto another lemon's tree](#grafting-a-lemon-onto-another-tree), or recolor its block. A whole tree's edit covers each of its lemons, and a rename of a whole tree renames its tmux session where the tree is one; a session keeps its tree's spot and letter. A lemon's rename gives it a display name, as `r` does in the inbox, and an empty name clears it. Archive and pin happen at once; snooze asks how long and moving asks which group, in the inbox's own dialogs. A lemon moved to another group leaves the group it was drawn in. `c` recolors the tree's block; block 0 has no color. |
| `[`, `]` | With a block zoomed, move its group to the earlier or later number (see [Places that stay put](#places-that-stay-put)). |
| `enter`, `o` | Jump to the chosen lemon, or the chosen tree's first lemon. |
| `backspace` | Back to the block, then out of it. |
| `/` | Search; `enter` chooses the match rather than jumping to it. |

The chosen lemon's card opens beside its tree's list, above or below it, wherever the screen has more room, and covers whatever is there. It is the inbox's card for that lemon: its session name and Brief-ID, model and context use, status, what it needs, project and branch, PRs, how long ago it reported, and the start of its last message. A chosen tree shows its first lemon's card. The card hides while you drag.

With only a block chosen, a letter chooses a tree rather than editing; to recolor the block, choose any of its trees and press `c`.

A key that chooses or does nothing, such as a letter no tree has, leaves select mode and says why, so the next key can't choose a tree.

## Grafting a lemon onto another tree

A tree is a terminal workspace, so a lemon that runs somewhere else, such as a reviewer started in a session of its own, stands on a tree of its own. To draw it on another lemon's tree instead, choose it in select mode and press `t`, or right-click it in the grove window and choose **To another lemon's tree**, then pick the tree. Typing narrows the list, which starts with the zoomed block's trees. From the command line:

```bash
lemonaid grove graft StoveHub --onto SillyOil   # draw StoveHub on SillyOil's tree
lemonaid grove ungraft StoveHub                 # put it back on its own tree
lemonaid grove grafts                           # every graft, and any waiting for its host
```

- **Only the drawing changes.** The lemon's window, pane and directory stay where they are, and choosing it jumps to where it runs. Its row in the tree's list shows its own session, and renaming the tree's tmux session leaves it alone.
- **A graft follows the lemons, not their sessions.** It is kept in lemonaid's database by Lemon-ID (by channel for a lemon without a brief), so it holds across restarts, resumes, rerolled IDs and renamed trees. A lemon grafted onto a lemon that is itself grafted stands where that lemon does.
- **It waits while the host is gone.** While the lemon it's grafted onto isn't live, a grafted lemon stands on its own tree, and it goes back when the host returns. Only `ungraft`, or **back to its own tree** at the top of `t`'s list, ends a graft.
- **It changes the tree, not the group.** A lemon stays in its own block: grafted onto a lemon in another group, it stands on a tree of the same name in its own block, as it would running in that session. Move it to the host's group with `g` as well.
- **The tree keeps its main lemon,** since a grafted lemon comes after the tree's own, even a group's lead, and with it the tree's tag. A grafted lead makes its host's tree the lead tree, with the letter `l`. A tree a graft empties leaves a bare tree, as a tree whose session ended does. `t` on a whole tree grafts each of its lemons.

## Gardening

Drag with the mouse to rearrange the grove. It's saved when you let go, and `esc` while dragging puts it back. While a drag is somewhere it can't be dropped, what you're dragging turns red and the bottom line says why in red; both clear as soon as it can drop there. A tree also moves with the arrow keys in [select mode](#select-mode), once `$` and its letter choose it.

- **In the grove view, drag a block to move it.** Its trees move with it.
- **Drag a block's edge or corner to resize it.** Its trees stay where they stand on the ground, but for those the moving edge would cut off, which it pushes back onto the block.
- **Zoomed into a block, drag a tree to move it** within its block. It stays wherever its trunk and the bottom of its crown are on the block's ground, its crown is within the block's sides (it may rise above the top), and it isn't on another tree; anywhere else turns red, naming the edge or the tree in the way. The packhouse's bays stay in order.
- **Zoomed into a block, drag a bare tree to move it, or off its block's ground to clear it.** A cleared bare tree's spot and letter are forgotten at once, as they otherwise are after 30 days; if its session comes back, it stands afresh.

The prompt line says what you're moving, or why it can't go there. A block can't go onto another block's ground, a road or the stream, or past the grove's top or left edge, and a block can't be made too small for its trees to stand in without standing on each other. A tree can't go onto another tree or past its block's edge. A bare tree can't go onto a tree.

## Places that stay put

The first time lemonaid sees a group it gives it a plot of ground near the middle of the grove, and the first time it sees a tree it gives the tree a spot in its block, as near its parent lemon's tree as it fits with room to spare, when its main lemon's parent stands in the same block (else near the block's lead, else near its first tree, and a block's first tree near the grove's middle), and a letter, taken from the words that tell it apart. Neither moves after that, unless you drag it. A block keeps its size and shape however many trees it gains. Its plot is sized for its first trees and one more; past that, a new tree is drawn smaller and squeezed in where it covers the least of the others, and nearer trees are drawn in front. `lemonaid grove resize` gives a full block more room.

- **A group that ends leaves open ground.** The outline stays, unnamed, and the next new group takes the open ground nearest the middle, so the grove doesn't hollow out. You can drag open ground (its middle moves it, its edge resizes it) or address it as `open:N`, its position in `show --json`'s `open` list. A block moved, resized or dropped over open ground takes that ground over.
- **A tree that goes leaves a bare tree, with no leaves, in its spot,** of the same kind it was. The spot is kept for 30 days in case its session comes back; the next new tree in that block takes the oldest free spot. You can move a bare tree or clear it away (see [Gardening](#gardening)).
- **New trees start small.** A tree whose oldest lemon is less than a day old is a sapling, and under three days a young tree. Every tree in a crowded block is drawn smaller, and grows again as the block empties.
- **A group keeps its block's number.** A group with lemons the first time lemonaid sees it takes the lowest number no group holds, and keeps it however many other groups come and go. A group left with no lemons holds its number for 5 days (`grove_number_hold_days` under `[tui]`), then frees it. To close a gap, move a group into it: in the window's block menu, **Earlier number** and **Later number**; in [select mode](#select-mode), `[` and `]` with the block zoomed. A move onto a group with lemons trades numbers with it (and their places in the inbox's group order); onto a free number, or one only an empty group holds, the group takes it and nothing else is renumbered. Numbers are saved in `grove.json`, so they differ per machine.

The layout is saved in `grove.json` in lemonaid's state directory (`~/.local/state/lemonaid`, or `LEMONAID_STATE_DIR`), per machine.

## The grove in a browser

lemonaid can serve the grove, and a page for each lemon, to a browser on another device: see [lemonaid stand](stand.md).

## The grove window (macOS)

The grove can also open in a native window that covers your terminal's window, drawn in pixels rather than terminal cells: finer trees, smaller text, smooth zoom, and the grove's layout from the same `grove.json`. It is a second view of the grove, and the inbox and the terminal grove keep working as before.

![The grove window: the same four blocks drawn in pixels, with finer trees and smaller text](images/grove-window.png)

Zoomed into a block, each tree's lemon list or short label has a border in the color of how recently its newest lemon reported: lime just now, then green, teal and blue toward deep sea blue, halfway there after `unread_half_life_hours` (2 hours; see [config](config.md)).

### Setting it up

A lemon can do this with you: ask it to set up the grove window, and it follows [for-lemons.md](for-lemons.md#setting-up-a-persons-tmux-keys). By hand:

1. Install lemonaid with the `web` extra (`pywebview`, which uses the system's WebKit). It runs on macOS only.

   ```sh
   uv tool install --force 'lemonaid-inbox[web]'
   ```

2. Add the summon key to `~/.tmux.conf`. This prints its lines, for `prefix Space` unless you pass `--key`:

   ```sh
   lemonaid grove window binding >> ~/.tmux.conf
   tmux source-file ~/.tmux.conf
   ```

3. Press `prefix Space` in any pane. The inbox starts the window in a hidden tmux session, `_lma_grove_window`, when it opens, so even the first press shows it at once. With no inbox open yet, the first press starts the window and shows it as soon as it's up.

The key replaces tmux's `next-layout`. Its lines work unchanged on other systems, where it opens the [terminal grove's popup](#the-grove) instead, so one tmux.conf serves every machine. To keep the terminal grove on a key of its own as well, bind its popup to `G` (see [the keys that work from any pane](tmux.md#keys-that-work-from-any-pane)).

The key writes to the window's socket (`grove-window.sock` in lemonaid's state directory) with `nc -U` rather than running `lemonaid`, so the window appears at once. It covers the window of whichever app was in front when you pressed it, and hands that app the focus back when it closes.

#### Where the window opens

At first the window covers the terminal you summon it from, and hides once you choose a lemon. Drag its top bar to move it, or an edge to resize it, and leave it away from the terminal, say on another display: from then on it opens there, and stays up after you choose a lemon, giving the terminal the focus while the window stays in view. Move it back over the terminal and it covers the terminal again. The top bar says which: `over terminal`, or `floating`. Clicking it, or pressing `T`, puts the window back over the terminal that summoned it, whichever it says, and forgets where you left it. The window opens on the Space you summon it from, so summoning it never switches you to the Space it was last on. Either way, after a jump it goes back to the whole grove. `Space`, or `esc` and `backspace` from the whole grove, go back to the terminal the same way, leaving a floating window up; `q` closes it.

Each set of displays, arranged as it is, keeps its own place, since macOS doesn't: the window remembers where you left it on the laptop alone and where you left it at your desk. With a set it hasn't seen, it covers the terminal. Connect or disconnect a display while it's up and it moves to its place for the new set.

It counts as over the terminal when it covers a tenth or more of the terminal's window (`grove_window_cover_share` under `[tui]`; see [config](config.md)).

#### Other terminals

The window isn't tied to tmux. Anything that can run a command can summon it: `lemonaid grove window show`, or, faster, a line written to its socket, as the tmux key does. Keep `lemonaid grove window run` running yourself, in a tab of its own or at login. In WezTerm, for example, a key in `wezterm.lua`:

```lua
{ key = "Space", mods = "LEADER", action = wezterm.action_callback(function()
  wezterm.background_child_process({ "sh", "-c",
    'echo show | nc -U "${LEMONAID_STATE_DIR:-$HOME/.local/state/lemonaid}/grove-window.sock"' })
end) },
```

Choosing a lemon switches to it the way the inbox does, through the front end it runs in: tmux, WezTerm or cmux. A tmux lemon switches the tmux client the window was summoned over; one whose pane is gone is resumed, as the inbox resumes it, unless it was lost with its tmux server, which `lemonaid restore` brings back.

### When the window doesn't appear

- **The key says the window did not start:** run `lemonaid grove window run` in a pane to see why, usually a missing `web` extra. Once it runs, leave it there or press the key again from another pane.
- **Nothing happens at all:** check the key is bound with `tmux list-keys -T prefix Space`.
- **Something else:** the window logs to `/tmp/lemonaid.log` (`$LEMONAID_LOG` when set) as `lemonaid.grove.window`, including the window it covered each time it was shown.

After upgrading lemonaid, `tmux kill-session -t _lma_grove_window` so that the next press starts the new build.

### Using it

- **The grove view** shows every block with each tree's tag under its trunk; a digit, or scrolling in, zooms into a block, where each tree's lemon list hangs under it. The list's title is its main lemon's row: the tree's tag, `◉` if the lemon is unread (in the color of its age), then its status, Brief-ID and how long since it reported (`now`, `4m`, `2h`), in a bubble while it's unread. Each other lemon has a row under it in the same columns, its key in the color of its status. The tree's place key is on its card.
- **Choosing:** a click on a tree, or a letter in a block, switches the tmux client you summoned it from to the tree's first lemon and hides the window. If it can't switch, the window stays and a message over the grove says why, until a key, a click on it or 10 seconds. A jump that takes over half a second logs when each of its steps finished. A click on a lemon's row in a list, or `.`, the tree's letter and the lemon's place in a block (`.s1`, as in the terminal grove), switches to that lemon. Hover a tree for its lemons' cards. On a phone, a tap on a tree with more than one lemon opens it full screen, with a row for each lemon to tap; a tree with one lemon switches to it.
- **Searching:** `/` searches Brief-IDs, then sessions and names, as the terminal grove's does. Blocks without a match fade, the view zooms to the block when every match is in one, `↑`/`↓` choose a match and `enter` jumps to it. Matches on [connected groves](#lemons-on-other-groves) are listed at the bottom.
- **Editing:** right-click a lemon's row or a tree to rename, snooze, archive, pin or unpin, move to another group, or [graft onto another lemon's tree](#grafting-a-lemon-onto-another-tree), or a block's ground to recolor it, give it an earlier or later number (it trades with a block that has the number, or takes a free one), or make it block 0 as the home group (block 0's menu gives it back its number); on a phone, tap the title above an open tree's rows for its block's menu: the terminal grove's select-mode edits, made by the same code. The same menu [ends a lemon, or a lemon with its whole tree](#ending-lemons-from-the-window). A right-click on a tree changes all its lemons. From the keyboard, `Tab` turns on select mode, as in the terminal grove: a block's digit, then a tree's letter for its first lemon, `.s1` for another, `$` and a letter for the whole tree, or `#` for the block (with a `,` before the letter of a tree past the 25th) opens the same menu beside it, where each edit's letter (`r s a p g t c`, as in the terminal, and `n` or `w` to end) or `↑`/`↓` and `enter` chooses it. While it's on, each tree's title in a block shows `$` before its letter, as `$s`. `Tab` or `esc` leaves select mode, and `backspace` backs out to the view it began in, then leaves it. So does a key that chooses nothing, such as a letter no tree has, and the window says why.
- **Gardening:** zoomed into a block, drag a tree to move it; its lemon list or short label goes with it, drawn where a drop there would put it, so you can see what it would cover. It moves by quarters of a grove unit, and the window judges the drop by the trees it draws, not by the terminal grove's cells and tags: the trunk must be on the block's ground, down to its foot, and the tree can't hide another or be hidden by one. It is ringed green where it may stand and red where it may not, with the reason at the bottom. A tree dropped closer to another than the terminal grove allows stays there: the terminal grove draws it at the nearest cell, smaller if it's crowded, and applies its own rule only once you move the tree there or with `grove plant`. An arrow key there may then step such a tree aside as well, to the nearest spot that rule allows. The packhouse's bays stay in order. Drag a bare tree to move it, or off its block's ground to clear it, as in the terminal grove: it is ringed amber, and drawn faint, where letting go would clear it.
- **Short labels:** `S` in a block swaps its lists for short labels, for a block so full that its lists overlap, and `S` again brings the lists back; the block's menu does the same. A short label has the tree's name and how long since its main lemon reported, then a line for that lemon: status, Brief-ID and how many reviewers the tree has (`+2 reviews`). With neither a status nor reviewers to count, its Brief-ID is in the title and it has no line. A lemon that isn't a reviewer keeps a line of its own, and so does a reviewer with a status such as `blocked`. A label always hangs right under its tree's trunk, sliding sideways where that keeps it clear of other labels and trees. `.` lists every reviewer with its number while you type the rest of its key (`.s1`), `.s` lists only that tree's, and `esc` folds them again. A reviewer here is a lemon whose brief is hidden. Each block keeps its choice, as the views are kept, and no block switches by itself: when a quarter or more of a block's lists overlap, the bottom bar mentions `S`.
- **Blocks:** in the grove view, drag a block or open ground (the dashed outline a group that ended leaves) to move it, or an edge or corner to resize it. The terminal grove's rules decide where it may go, and its outline shows green or red as you drag, with the reason at the bottom.
- **Keys:** `esc` cancels a drag. `esc` or `backspace` backs out of a block, then goes back to the terminal (in a browser, its back button backs out of an open tree, then a block, but never leaves the page), as `Space` (the summon key's own key) does from anywhere: over the terminal, the window hides, and floating, it stays up. `T` puts the window back over the terminal. `q` closes the window. `-` and `+` make the labels smaller or larger in the view you're in; the packhouse keeps its own size once you change it there, so it can be larger (up to 2.5, against 1.3 elsewhere) without the other blocks, and inside it the text is that size alone, whatever the zoom. `.` puts the grove view back to its fit, and `.` twice does so in a block. `?` lists the keys for the view you're in. `U` (the inbox's `usage_view` key) shows the usage table in a box. Holding `;` (the terminal grove's `grove_flip_key` and `grove_flip`) shows each lemon's PRs, branch, model and age in a block, where a click on a PR number opens it, and each tree's mid-turn lemons, fullest context and latest report on its tag in the grove view. Labels share one text size within a view, which (except in the packhouse, where it is only its `+` size) follows the zoom between a smallest and a largest size. Zoomed far out, each tag shows only its key; zoomed far in, the text stops growing while the trees do, so the labels spread apart.
- **Remembering:** the whole grove and each block keep their own last pan and zoom for each size of window, so a laptop's screen and a monitor keep their own, and a window within 10% of a kept size, both ways, reuses and updates that size's views and text size; at a size the window hasn't had yet, a view starts from the nearest size's, with the same middle and zoomed as far past its fit. A summon always opens on the whole grove. Taking the focus away and back, by a click, `cmd+tab` or a Space change, leaves the view where it was. The label sizes follow the same way, for each size of window. They are kept by whoever is looking and never by the grove's server: a browser keeps them in its own storage, for each grove it opens, and the window on this machine keeps them in `grove-window.json` beside `grove.json`, for its own grove and each remote one it shows, so another laptop, monitor or browser never inherits a zoom set elsewhere.
- **Looks:** the top bar is the terminal grove's: the lemon and tree counts and the status chips. The window is solid by default; `grove_window_opacity` under `[tui]` (see [config](config.md)) lets your terminal show through it. Mid-turn lemons and their tags pulse, as in the terminal grove. Each lemon's emoji follows its key in its list, and a pinned lemon is marked at the left of its row, and of its tree's tag when it's the tree's first.
- **Paths:** the `\` key shows or hides footpaths, which run from the tree a lemon's parent stands on to the tree the lemon stands on, under the labels and crowns. A lemon whose parent has ended takes its nearest live ancestor. Paths heading the same way share ground until they spread apart, so at most about 11 leave any one point, and a shared path is wider for each child it leads to. A child in another block gets a line of stepping stones; the packhouse draws none. Each window or browser keeps its own choice; until the key is pressed there, `grove_window_paths = true` under `[tui]` shows them. The terminal grove draws no paths.

The window only reads the grove, every 3 seconds, and writes it only when you drop a tree, a bare tree or a block.

### Ending lemons from the window

A lemon's or a tree's menu, in the window, a browser, or a phone's edit sheet, has two more edits:

- **End lemon** ends the lemon as `lemonaid lemon end` does: its harness, waiters and pane stop, its inbox card is archived, and its brief goes to the attic. Its children stay, still linked to it. On a tree, it ends each lemon on the tree. It also tosses the lemon's tmux session when no other live lemon is in it, as `lemonaid place toss` does.
- **End with its whole tree** ends the lemon and every live descendant, deepest first, then tosses each tmux session the ended lemons leave with no other live lemon in it, as `lemonaid place toss` does.

You can try to bring an ended lemon, and any place tossed with it, back with `lemonaid lemon resume <lemon> --recreate`, but that won't restore work lost when a place is removed, so each asks first, and the answer defaults to No: `y` or *Yes, end them* goes ahead, and `n`, `enter` or `esc` cancels. The question lists each lemon, with its Status when that is not `done` and any live children that will stay, and each place, with what it closes and releases. Beside a place is any reason a plain `place toss` would have refused it, such as uncommitted work or commits not in `origin/main`, and any client that would be moved off it.

Saying yes forces both: a lemon ends whatever its Status, and a place is tossed as `place toss --yes --force` tosses it. Some things still stop one lemon or place, and the result says which:

- a place a forced toss refuses as well: a protected session, or the checkout of the lemonaid you are running;
- a lemon `lemon end` can't stop, such as one with no brief, which also keeps its place from being tossed, as does any lemon that arrives there meanwhile;
- a lemon whose Status changes while the others end, or a place that has more to lose by its turn than the question showed: new uncommitted work, another window, other directories.

If anything the question showed has changed by the time you say yes, nothing is ended, and the result asks you to open it again.

### Another machine's grove

```sh
lemonaid grove window remote http://grove-host:8770/
```

opens the web grove another machine serves (`lemonaid stand serve`, see [stand.md](stand.md)) in a window of its own. It shows that server's own pages, as a browser does, so it always matches the server's version and look. Gardening there changes that machine's grove, and the window redraws as soon as its server says the grove changed. Opening a lemon shows its page in the same window, and going back (the lemonaid icon, or the prefix key twice) returns to the whole grove. A chat room or PR a page links to opens in your browser.

The window has no macOS title bar, like this machine's own grove window. Drag it by the grove's top bar or a page's header, and resize it from its edges and corners; `cmd+w` closes it. Double-clicking the top bar or a header does what your macOS setting says a title bar's double-click does (zoom, unless you chose minimize or nothing), and `cmd+shift+0` zooms the window to fill the screen and back. A lemon's page and the other phone-style pages move and zoom the window by their header only when the grove's server runs this release or later.

Given several addresses (`lemonaid grove window remote http://studio:8770/ http://build-box:8770/`), it keeps one window for each grove and shows one at a time. The prefix and then `g`, or the *Groves* menu, shows the next grove's window in the same place and size and hides the one you were in, so each keeps its page, its stream and its pairing cookie, and switching back redraws nothing. Closing the window you see closes them all.

#### Switching groves from the window

The lemonaid logo at the top left of either window, this machine's own or a remote one, opens the grove picker in the whole grove and in a block, as does the chip beside it, which names the grove in its color once it has a name or color ([naming the grove](#naming-the-grove)) and says `LEMON GROVE` until then: the groves the window was given, then the ones added in its *groves* panel, which *Add or edit groves* in the picker opens. The panel adds a grove by name and address and edits a grove's name and color, as a phone's settings page does ([stand.md](stand.md#switching-between-groves)). Editing *this grove* names it as [naming the grove](#naming-the-grove) describes. Choosing a grove the window holds shows that window; choosing another opens that grove's own canvas in the window you are in, and the picker there offers the way back. A grove that serves only paired browsers shows its pairing page in the window the first time, and the window keeps the cookie after that.

This machine's own window goes by the machine's name in the picker, and keeps its list of groves in `grove-window.json`, since its page keeps nothing between runs. Showing another grove there, it still hides with `Space` and is summoned by the tmux key, and the picker's entry with this machine's name brings its own grove back.

## Lemons on other groves

Connect a grove that another machine serves with [`stand serve`](stand.md), and `/` finds its live lemons too, in the inbox, the terminal grove, the grove window, and the stand's canvas and [phone list](stand.md):

```sh
lemonaid grove connect http://orchard:8770            # a stand with no pairing
lemonaid grove connect https://orchard:8770 7F3K-92QD  # one that serves only paired browsers
lemonaid grove connect https://192.168.1.20:8770 7F3K-92QD --ca ca.crt  # one on the local network, with its own certificate
lemonaid grove connect https://192.168.1.20:8770 --also https://orchard.tailnet.ts.net  # where your other devices open it
lemonaid grove connected                                  # each connected grove, and whether it answers
lemonaid grove disconnect orchard
```

The code comes from `lemonaid stand pair --view-only` on the other machine, works once, and pairs this machine as a device there, which `lemonaid stand devices` lists and can revoke. View only means this machine can list that grove's lemons and do nothing else there: it can't open their pages, read their conversations or send them anything. That is all that searching, pulling in and following need. A code made without `--view-only` lets this machine do everything a paired browser can, which only the macOS grove window uses, to open those lemons' pages. The grove goes by `--name` here, else the name it was given ([naming the grove](#naming-the-grove)), else its machine's name; one served by an older lemonaid with no name goes by its address. With nothing connected, searches cover this grove alone.

A stand on the local network ([`serve --lan`](stand.md#on-the-home-network-with-pairing)) has a certificate from an authority made on its machine, which this one doesn't know. Copy that authority's `ca.crt` here, never a `.key` file, and pass it as `--ca`. It is kept with the connection and trusted for that grove alone, so pairing again doesn't need it, and the file can go. `connect` needs the file unless Python already trusts that authority, which on macOS it doesn't learn from the keychain. Without the grove window running, your browser opens the lemons' pages, and needs the authority in a trust store it uses. The address you connect to must be one the certificate names.

Your other devices may reach that stand at another address than this machine does, such as a tailnet one whose certificate they already trust. Give it as `--also`: a page this machine serves to them opens the other grove's lemons there first, and at the address you connected to when that doesn't answer. A page served over `https` can't check an `http` address first, so it uses one only when no other answers. Running `connect` again without a code keeps the pairing.

A search lists the other groves' matches after this one's, each with its grove, its key there, its status, block and tree. It covers every live lemon, hidden ones included, but not bookmarks, which are terminals on the other machine.

- `Enter` opens the lemon's page on its own stand:
  - On a page the stand serves, in a browser or `grove window remote`, it opens in place of that page, as [switching groves](stand.md#switching-between-groves) does. The [home keys](stand.md) return to the grove you opened it from, shown whole, and there they open the lemon again. The browser's back, or a phone's back swipe, returns to the block or group. That needs the other stand to run a lemonaid with this too. This device needs its own pairing with the other stand, and to trust its certificate; if it can't reach or trust that stand, a line says so. Trusting one grove's `ca.crt` doesn't cover another's: on a Mac, `security add-trusted-cert -r trustRoot -p ssl -k ~/Library/Keychains/login.keychain-db ca.crt` trusts it for the grove window and Safari.
  - In the [grove window](#the-grove-window-macos) on this machine, and from the inbox and the terminal grove while that window is running, it opens in a second window that is already paired and trusts the `--ca` you connected with. With a view-only connection, that window says it can only list them; open the lemon in a browser paired with that stand instead, or connect again with a code made without `--view-only`.
  - From the inbox and the terminal grove with no grove window running, it opens in your browser, which is a device of its own too.
- `Tab` shows the lemon's whole block, with that lemon marked, in select mode. The keys are the ones that choose in your own grove: a letter for a tree's first lemon, `.s1` for another, `$s` for the whole tree, `#` for the block, and a digit for another block. Each choice opens a menu of what you can do with it: open a lemon's page, or [pull it in or follow it here](#pulling-in-lemons-from-other-groves). The arrows move the mark too, and `Enter` opens the marked lemon's menu.
- `Backspace` shows the other grove whole. `Esc` or `Tab` goes back to the search, the chosen match and the view as you left them.

Looking and pulling in change nothing there: nothing on the other grove can be renamed, moved, archived or rearranged from here, and looking changes nothing in either grove's layout. Select mode's search covers this grove alone.

One background process keeps a copy of each connected grove and updates it as the other machine reports changes, so a search never waits on the network. When a grove stops answering, its lemons stay in the search as they were last seen, marked offline, until it answers again. The copies and the pairing cookies are kept in `grove-pairing/` beside the inbox database, readable only by you. A view-only cookie lets whoever holds it read the other grove's list: its lemons' names, statuses, branches, directories and PR links. That covers every lemon the other grove holds, hidden ones included, and any it has pulled in from a third grove, whose machine never paired this one, along with that grove's address. One that isn't view only is as good as a paired browser's. So connect over `https` or a private network such as a tailnet.

### Pulling in lemons from other groves

On a phone, search for the lemon and hold its row: a sheet asks which group to pull it into, or the name of a new one. Hold one shown here to remove it from this view, or, when a tree or block you follow shows it, to stop following that. Following is started from the larger views below.

While you look around another grove, choosing a lemon, a tree or a block opens its menu:

- **Pull into one of your groups** (`p`), on a lemon, shows that lemon in your own grove.
- **Follow this tree in one of your groups** (`f`), on a tree, shows every lemon on it. One that joins it appears here, and one that leaves it goes.
- **Follow this block in one of your groups** (`f`), on a block, does the same for the whole block.

Then a list asks which group: choose one of yours, type a name for a new one, or press `Enter` for "no group", which puts it in the packhouse, or in block `0` without one. A followed tree stands here as a tree, and each lemon you pulled in has a tree of its own, all labelled with their grove's name. Their keys here stay the same whatever is renamed or regrouped over there. Choosing something again moves it to the group you pick.

- Its key opens its page on its own stand. In select mode, or on the window's right-click menu, `l` looks around it and `x` is "Remove from this view". The other edits are refused, since the lemon is changed on its own grove.
- The inbox lists them in their group, below the group's own lemons, and they fold with it. Those in no group are in a section of their own below the inbox's lemons. `Enter` opens the page, `Tab` looks around and `x` removes; `Tab` on the group's header or a local lemon still folds the group.
- Each lemon is shown once. A lemon you pulled in stays in its group whatever you follow, and a tree you follow comes before its block. Removing a lemon that a follow shows ends that follow.
- They count toward the status and unread counts while their grove answers. When it doesn't, they keep their places, marked offline and uncounted.
- When a lemon, tree or block you chose is no longer there, a line says so until you remove it. Another with the same name never takes its place.

A lemon with no brief can't be pulled in by itself, since nothing identifies it for good, but following its tree or block shows it. Following needs the other machine's lemonaid to be recent enough to give trees and blocks lasting IDs. All of this is only what this machine shows: no brief, group membership, graft or task changes on either side, and `lemonaid grove disconnect` forgets what you chose of that grove.

## From the command line

```bash
lemonaid grove open              # the grove full-screen here; choosing a lemon switches to it
lemonaid tmux popup grove        # the same, in a tmux popup over this client
lemonaid grove show              # draw the grove in this terminal, once
lemonaid grove show 2            # draw block 2 zoomed in
lemonaid grove show --plain      # characters only
lemonaid grove show --json       # blocks, trees, spots, letters, lemons, roads and the stream
lemonaid grove move 2 40 10      # put block 2's top-left corner at column 40, row 10
lemonaid grove resize webapp 60 18 # by digit or by group name
lemonaid grove reshape 2 6       # 2 rounds its corners most, 12 squares them
lemonaid grove plant 2 c 30 8    # stand tree 2c at 30,8 in its block's plot
lemonaid grove move open:0 40 10 # open ground is open:N; resize takes it too
lemonaid grove clear-open        # forget open ground left by groups that ended
lemonaid grove clear-open open:1 # or just one
lemonaid grove graft StoveHub --onto SillyOil  # draw a lemon on another lemon's tree
lemonaid grove ungraft StoveHub  # and back on its own
lemonaid grove grafts            # every graft; --json for lemons
lemonaid grove home Ada          # draw Ada's group as block 0; "" for none
```

The grove is 210 columns by 60 rows at full size. A larger grove is drawn smaller to fit the screen. `show --json` is meant for lemons.

### Gardening by a lemon

A lemon can garden your blocks for you: tidy each block so its trees stand on top of their lemon lists, their tags clear of their neighbors, and its lead nearest the grove's middle. It works in a copy of the layout, so nothing you see moves until you agree, then applies it in one step:

```bash
lemonaid grove propose .z/grove.json                    # copy the live layout to a file
lemonaid grove show --json --layout .z/grove.json       # its layout, and warnings about what looks off
lemonaid grove plant 5 g 60 21 --layout .z/grove.json   # stand tree 5g at 60,21 in its plot
lemonaid grove move 6 2 2 --layout .z/grove.json        # move, resize, reshape and clear-open take --layout
lemonaid grove show 5 --plain --layout .z/grove.json    # draw block 5 with your live trees and lemons
lemonaid grove apply .z/grove.json                      # give the live grove the file's plots and tree spots
```

`show --json` lists `warnings`, judged on a screen of `--width` by `--height` (your terminal's by default): a tag that runs into or sits level beside another tree in the grove view, a crown past its block's edge, a trunk off its block's ground, a lead with another tree nearer the grove's middle, and a lemon list drawn away from its tree when zoomed in. They are advice for the lemon, which reads them with the drawing; they don't refuse anything.

The file is in `grove.json`'s format. `apply` copies each block's plot (place, size and roundness) and each tree's spot; a tree the proposal didn't move moves with its block, and a smaller block pushes back the trees it cuts off. A group that ended since the proposal is skipped, and one that started since keeps its plot. `plant` and `apply` refuse a tree moved where a drag couldn't drop it, naming the edge or the tree in the way; `apply` also refuses a block on another block's ground, a road or the stream, and `reshape` won't round a block's corners out from under a tree. An open grove shows the new layout on its next refresh, and a drag under way is checked again against it when you let go.

To tell a lemon "clean up 5e", see [Naming a lemon by its key](keybindings.md#naming-a-lemon-by-its-key).
