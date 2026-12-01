# The grove

![The grove: four blocks of trees around a packhouse, each tree tagged with its session and a status color](images/grove-overview.png)

Zoomed into a block, each tree lists its lemons:

![One block of the grove zoomed in, each tree beside a card for its lemons](images/grove-block.png)

The grove is a map of your lemons that keeps each one in the same place, so you can find a lemon by where it lives instead of scanning a list whose order changes with every status. Press `Space` in `lma` to open it, and `Space` again to close it. Clicking the attention bar at the top of the inbox or of the brief view opens it the same way, unless `grove` is unset in `[tui.keybindings]`. In tmux, from the sidebar or any pane too small for a map, it opens in a popup over the whole window instead, with a 3-cell margin (`popup_margin` in `[tmux-session]`). To open that popup from anywhere, bind a tmux key by adding what this prints to your tmux.conf:

```sh
lemonaid tmux popup grove --binding Space --title ' lemon grove '
```

This replaces tmux's default `prefix Space` (`next-layout`). Choosing a lemon in the popup switches the window you opened it over to that lemon and closes the popup.

A lemon whose recorded tmux pane is missing or cannot be verified shows an `x` and a `no jump` label, while keeping its brief status color. Select it or find it with `/` to see why the jump is unavailable. A lemon lost with its tmux server says to run `lemonaid restore` to bring it back, or `lemonaid restore dismiss <channel>` to clear it. Its blocked request stays visible even after its terminal has gone; use the inbox to inspect its brief and resume it when appropriate.

The popup is lemonaid's fast tmux popup, which any app can use: the grove keeps running in a hidden tmux session named `_lma_grove`, as the scratch pane's inbox lives in `_lma_scratch`, and the popup shows that session, already drawn. `lma` starts it in the background when it opens inside tmux, and one from an older install is replaced. There is one grove, so opening it on one client closes it on any other, and a choice always switches the client it shows on. See [tmux.md](tmux.md#fast-popups).

- **A group is a block:** a patch of ground with its own color, outline, texture and signpost.
- **A tree is a terminal workspace** (a tmux session or a WezTerm workspace; for lemons outside both, their directory). An author and its reviewer share a tree, and a lemon that runs elsewhere can be [grafted onto another lemon's tree](#grafting-a-lemon-onto-another-tree). Its tag shows the name given to its main lemon, in the inbox or with `inbox rename`, and otherwise its session's name (except in the packhouse, where a bay holding one lemon shows that lemon's name, as the inbox does, since tmux's own session names like `22` say nothing), after the main lemon's emoji (`inbox emoji`). A `▐` just left of the tag means the main lemon is pinned.
- **Lemons hang on their tree,** colored by brief status: the inbox's yellow for `blocked`, green for `merge`, brown for `review`, red for `alert`, teal for `running`, blue (hollow) for `done`, grey otherwise. A lemon mid-turn gently dims and brightens over 4.5 seconds (`grove_pulse_seconds` in `[tui]`), in 64 steps, staying visible throughout, and its tree's tag pulses with it. Idle lemons are dimmed but never hidden: the grove shows hidden and folded lemons too, so nothing moves out of its spot.
- **The lead tree** (the group's lead, as the inbox works it out) stands nearest the grove's middle (the packhouse, when it's on), flies a pennant in its block's color, and has a crown (`♛`, as in the inbox) and the letter `l`, and its lead lemon comes first on it, unless a graft put the lead there. HQ, the lead of the lemons in no group, gets `l` in block `0`.
- **The lemons in no group** are block `0`, HQ among them: an ordinary block signed `0 NO GROUP`, at the grove's middle where the roads meet. With `grove_packhouse = true` under `[tui]` they stand in **the packhouse** there instead, each session as a bay, which reads more easily once there are many of them. Turning it on or off keeps both layouts, so turning it back restores the packhouse, its bays and block 0's trees where they were.
- **Numbering from 1:** with `grove_first_block = 1` under `[tui]`, the lemons in no group (or the packhouse) are block `1` and the groups are numbered from `2`. Every key that names a block follows, in the inbox too. This page says block `0` either way.
- **A home group** shares block `0` with the lemons in no group, under its own name and color, and its lead leads block 0. It suits a group that stands in for the packhouse, such as a main lemon's. Set it with `lemonaid grove home <group>` (`""` for none) or a block's menu in the window. The other blocks are numbered in the inbox's group order, which the window's block menu also changes.
- **Roads and a stream** are landmarks: laid once, saved with the layout, and drawn in the gaps between blocks. No block but block 0 or the packhouse stands on them. A road crosses the stream on a bridge.

## The title bar

The title row shows how many lemons there are, then the attention bar: the same status chips as the inbox (`?4 N1 m3 r13 d1`), with each status in its own fixed slot so a chip stays put when another appears or goes. Lemons whose brief has no status that has a chip are counted together as `○n`.

On a narrow screen the key hints give way first, a hint at a time from the left, then the whole bar if it still can't sit beside the lemon count.

## Keys

| Keys | What they do |
|------|--------------|
| a digit | Zoom into that block. The inbox shows each lemon's key on its row, and typing one there jumps the same way. While you type, the inbox lists only that block, every lemon in it even in attention mode, grouped by tree as the grove lists them (a tree's main lemon with its reviewers right below it), and marks the lemons of the tree you've reached (`5.e`) with `▸`; `esc` or `backspace` returns the inbox as it was. Blocks are numbered in the inbox's group order, so `2` is the second group in your list; lemons in no group are `0`. A second digit reaches block 10 and up (`1` `0`). |
| a letter | Jump to the first lemon on that tree, its main lemon, however many lemons join it. `l` is the lead tree. |
| a dot, a letter, then a number | Another lemon on that tree: the number counts from the first, so `.s1` is the second lemon, such as a reviewer, and `.s2` the third. Past `.s9` they are `0` and a letter (`.s0a` is the eleventh). `.s` on its own waits for the number; `esc` or `backspace` backs out. A tree's main lemon is always first: a lemon grafted onto the tree comes after the tree's own, then a lemon whose brief is hidden (a reviewer's) comes after one whose brief isn't, then a lemon comes after its parent (as `lemonaid lemon parent` records it) on the same tree, then the lower window, then the older lemon. |
| arrows | Pan the grove when it is too big for the screen, 2 columns or 1 row at a time (`grove_pan_columns` and `grove_pan_rows` in `[tui]`); it shrinks to fit only so far, so its trees stay readable. |
| `Shift` and an arrow | Move the view a whole screen that way. |
| `Shift` and a digit | Jump to a screen-sized part of the grove around the grove's middle: `1` north, then clockwise to `8` north-west (`!@#$%^&*` on a US keyboard). `Shift`+`0` or `Home` centers the grove's middle. `Alt` and a digit does the same on any keyboard. The grove opens where you left it. |
| `/` | Search Brief-IDs, then sessions and names. Blocks without a match fade; when every match is in one block, the grove zooms to it. `↑`/`↓` choose, `enter` jumps. |
| `esc` | Back out one step: out of a tree, out of a block, out of the grove. |
| `backspace` | Clear the part of a key typed after the block's digit (`.s1`), then zoom back out to the whole grove, then close the grove as `esc` does. It closes the grove only after a pause: once a Backspace has cleared something, each Backspace that follows within 0.6 seconds of the one before does nothing, so a held or double-tapped Backspace stops at the whole grove. In the inbox, it clears what was typed so far and closes the key bar, which, like the grove's prompt line, shows the typed key in its block's color. |
| `Tab` | Enter [select mode](#select-mode), where keys choose a lemon or a tree without jumping, show its card, and rename, snooze, archive, pin, move or recolor it. |
| `q` | Close the grove at once, from anywhere but where you're typing, a search or an edit's dialog, which take it as text: `lma` returns to the inbox and the popup hides. |
| `Q` | Quit the process the grove runs in (`lma`, or the popup's resident, which the next opening starts afresh); it too is text in a search or a dialog. |
| `Space` | Close the grove from anywhere in it, except while typing a search. |
| `?` | List every key for the view you're in, the grove or a block. Any key closes the list. |
| `U` | Show usage for each limit window over the grove, as in the inbox (`usage_view` in `[tui.keybindings]`); `U`, `q`, `Escape` or `Backspace` closes it. It is text in a search, and a letter after a dot. |
| hold `;` | In a block, show each lemon's PR numbers and branch (or directory) where its name was, its model where its Brief-ID was, and how long since it reported where its context use was. In the grove view, each tree's tag shows how many of its lemons are mid-turn of how many, its fullest context and how long since its latest report (`1/3 · 88% · 4m`) in place of its name. Let go to see names again. See `grove_flip` in [config.md](config.md) for a key that toggles instead, or a different key. |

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
| `↑`, `↓` | With a lemon chosen, the next or previous lemon on its tree. |
| arrows | With a whole tree chosen, move it a step within its block, or five with `Shift`. A step onto another tree hops past it to the next spot that's clear; a step it can't take at all flashes the tree red and leaves it where it was. The move is saved once the arrows stop, or at the next other key. The packhouse's bays don't move. |
| `r`, `s`, `a`, `p`, `g`, `t`, `c` | With a tree or a lemon chosen: rename, snooze, archive, pin or unpin, move to another group, [graft onto another lemon's tree](#grafting-a-lemon-onto-another-tree), or recolor its block. A whole tree's edit covers each of its lemons, and a rename of a whole tree renames its tmux session where the tree is one; a session keeps its tree's spot and letter. A lemon's rename gives it a display name, as `r` does in the inbox, and an empty name clears it. Archive and pin happen at once; snooze asks how long and moving asks which group, in the inbox's own dialogs. A lemon moved to another group leaves the group it was drawn in. `c` recolors the tree's block; block 0 has no color. |
| `enter`, `o` | Jump to the chosen lemon, or the chosen tree's first lemon. |
| `backspace` | Back to the block, then out of it. |
| `/` | Search; `enter` chooses the match rather than jumping to it. |

The chosen lemon's card opens beside its tree's list, above or below it, wherever the screen has more room, and covers whatever is there. It is the inbox's card for that lemon: its session name and Brief-ID, model and context use, status, what it needs, project and branch, PRs, how long ago it reported, and the start of its last message. A chosen tree shows its first lemon's card. The card hides while you drag.

With only a block chosen, a letter chooses a tree rather than editing; to recolor the block, choose any of its trees and press `c`.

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
- **Zoomed into a block, drag a tree to move it** within its block. It stays wherever its trunk and the tag it stands on are on the block's ground, its crown is within the block's sides (it may rise above the top), and it isn't on another tree; anywhere else turns red, naming the edge or the tree in the way. The packhouse's bays stay in order.
- **Zoomed into a block, drag a bare tree to move it, or off its block's ground to clear it.** A cleared bare tree's spot and letter are forgotten at once, as they otherwise are after 30 days; if its session comes back, it stands afresh.

The prompt line says what you're moving, or why it can't go there. A block can't go onto another block's ground, a road or the stream, or past the grove's top or left edge, and a block can't be made too small for its trees to stand in without standing on each other. A tree can't go onto another tree or past its block's edge. A bare tree can't go onto a tree.

## Places that stay put

The first time lemonaid sees a group it gives it a plot of ground near the middle of the grove, and the first time it sees a tree it gives the tree a spot in its block, as near the block's lead as it fits with room to spare (else near its first tree, and a block's first tree near the grove's middle), and a letter, taken from the words that tell it apart. Neither moves after that, unless you drag it. A block keeps its size and shape however many trees it gains. Its plot is sized for its first trees and one more; past that, a new tree is drawn smaller and squeezed in where it covers the least of the others, and nearer trees are drawn in front. `lemonaid grove resize` gives a full block more room.

- **A group that ends leaves open ground.** The outline stays, unnamed, and the next new group takes the open ground nearest the middle, so the grove doesn't hollow out. You can drag open ground (its middle moves it, its edge resizes it) or address it as `open:N`, its position in `show --json`'s `open` list. A block moved, resized or dropped over open ground takes that ground over.
- **A tree that goes leaves a bare tree, with no leaves, in its spot.** The spot is kept for 30 days in case its session comes back; the next new tree in that block takes the oldest free spot. You can move a bare tree or clear it away (see [Gardening](#gardening)).
- **New trees start small.** A tree whose oldest lemon is less than a day old is a sapling, and under three days a young tree. Every tree in a crowded block is drawn smaller, and grows again as the block empties.
- **Reordering groups renumbers blocks** but doesn't move them, so the digits always match the inbox.

The layout is saved in `grove.json` in lemonaid's state directory (`~/.local/state/lemonaid`, or `LEMONAID_STATE_DIR`), per machine.

## The grove in a browser

`lemonaid grove serve` serves the grove window's page over HTTP, for a machine you reach over a network rather than sit at, such as one running an OpenClaw gateway. By default it listens on the machine's Tailscale address (`tailscale ip -4`), port 8770, so only your tailnet reaches it; `--host` and `--port` choose another. Open `http://<machine>:8770/` in any browser.

Plain HTTP is enough to use it. For an HTTPS address as well, which a phone needs to install a site as an app, put Tailscale's own proxy in front of it: `tailscale serve --bg --https=8443 http://<tailscale address>:8770` serves it at `https://<machine>.<tailnet>.ts.net:8443/`, with a certificate, to your tailnet only, and keeps the plain address working beside it. Tailscale documents only `127.0.0.1` as a proxy target, though 1.104 proxies to the tailscale address too; if yours refuses it, run `lemonaid grove serve --host 127.0.0.1` with `http://127.0.0.1:8770` as the target, which leaves only the HTTPS address. Behind that proxy the server tells browsers apart by the address it forwards.

> [!WARNING]
> **The web grove has no security of its own.** There is no login, no encryption (plain HTTP) and no per-user access: anyone who can reach its address can do everything the page can, on every lemon. Its only protection is the network it listens on. To use it from anywhere but the machine itself, put both ends on a private network you control, such as a [Tailscale](https://tailscale.com) tailnet, and never bind it to a public, shared or LAN-wide address. On the machine itself, `--host 127.0.0.1` keeps it to local browsers.

The page draws, searches and gardens as the grove window does. The server re-reads the grove every few seconds and after each edit, and tells each open page as soon as what it draws has changed, over a stream of server-sent events the page keeps open (`/api/changes`); A browser gets two such streams, so its pages' calls always have connections left; a page past those two, or whose stream is down, asks every few seconds instead. Unless it serves only paired browsers (below), there is no login: anyone who can reach the address can rearrange the grove, edit lemons, and type to them there.

A phone is sent from `/` to `/groups` instead, since the grove is drawn for a mouse and a keyboard: a list of the groups, each with how many of its lemons have which status, and under each group its lemons, most urgent first. Tapping a lemon opens its page. The lemonaid icon at the bottom left of every phone page does what the prefix key twice does (below): from a lemon's page or a group it goes to the list of groups, and from that list back to the lemon you last had open. The bar at the bottom of the list and the settings page then holds as many lemons as the screen is wide enough for: first the pinned ones, in the inbox's order, then the ones that last had a message from you or to you. Each keeps its place while it is among them; a lemon that newly has a message takes the place of the one that has gone longest without, so you can learn where to tap for each. The phone remembers those places, and each device has its own. A lemon's page has an `edit` button, and holding a lemon in a group's list or in the bar opens the same edits: rename, snooze, pin or unpin, move to another group, or archive, the grove window's own edits for one lemon. Holding a group in the list of groups opens its edits: rename it, set its color (empty clears it), or delete it, which asks once more first and leaves its lemons as they are. What an edit did, or why it didn't, stays at the bottom of the screen until you tap it away. `/grove`, or *Canvas* on the settings page (the gear at the top of the list), shows the grove itself on any device. Opened over HTTPS (see above), Chrome on Android can install the grove as an app (menu, then *Add to home screen*), which opens on that list with no browser bars. It is called lemonaid; `grove serve --name` names it otherwise, to tell two machines' groves apart.

Jumping to a lemon opens its page: the brief on the left and the conversation on the right, read from the harness's own record (Claude's transcript, Codex's rollout, or the OpenClaw gateway's `chat.history`). On a narrow screen the two become tabs. The box at the bottom sends what you type through the lemon's front end, so its harness takes it as your own words: typed into its tmux or WezTerm pane (only when the pane shows an empty prompt), or sent with OpenClaw's `chat.send`. A lemon in cmux can't be typed into, so there the box sends mail, which the lemon reads as a message rather than as you, and the page says so before you send. What you type and haven't sent stays in the box, in that browser, when you leave the page or reload it. The page shows what the lemon writes within a second or so: the server looks for a change in its conversation or its brief once a second while the page is open, and tells the page over a stream like the grove's.

A message can take files with it. The paperclip at the left of the box picks one or more (on a phone, from photos, the camera or files), and pasting a file or image into the box or dropping one on it does the same. Attaching never sends: each shows above the box, an image as a thumbnail and any other file as a card with its name and size, with a round button to remove it, and goes only with the message, when you press send, typed text or not. Attached files stay with the draft when you leave the page or reload it. Each file uploads to the server as soon as you pick it, so a large one takes a moment, and send waits until it has arrived. An OpenClaw lemon gets the files themselves, through `chat.send`'s attachments. That needs the held gateway connection below (the `openclaw` extra), since `openclaw gateway call` takes a call on its command line, which is too short for a file; without it, an OpenClaw lemon's page has no paperclip, and a send whose connection fails says so rather than falling back. Any other lemon gets each file's path on the server's machine after your text, and reads it from there.

The server keeps each file at `attachments/<id>/<name>` under lemonaid's state directory (`~/.local/state/lemonaid` unless `LEMONAID_STATE_DIR` says otherwise) and removes files kept more than 30 days at the next upload. A name keeps only letters, digits, `.`, `_`, `-` and spaces, every other character becoming `_`, and can't name a hidden file or another directory. A file may be at most 20 MB, OpenClaw's own default, and a message may take at most 10. OpenClaw refuses an image larger than its model can take, and the page says so.

With the `openclaw` extra installed (`uv tool install 'lemonaid-inbox[openclaw]'`), `grove serve` keeps one connection open to the OpenClaw gateway on the same machine, so an OpenClaw lemon's page reads and sends in tens of milliseconds rather than the second each `openclaw gateway call` takes. It signs in as a device of its own, which the gateway pairs without asking because it connects over loopback; its key is `openclaw-device.pem` in lemonaid's state directory. Without the extra, or when the connection fails, it uses the CLI.

A browser on the server itself (`localhost`) switches the terminal instead, as the grove window does.

#### On the home network, with pairing

`lemonaid grove serve --lan` serves a laptop's grove to your phone or another computer on your home network, and only to browsers you have paired. It listens on the address of the interface that carries the default route (never on `0.0.0.0` or a VPN's tunnel), answers only browsers on that interface's subnet, and answers only requests addressed to that address or the laptop's `.local` name, which stops another site's page from reaching it by re-resolving its own name to the laptop. It serves only while the default gateway's MAC address is the router recorded as home, and checks every few seconds, so you can leave it running: away from home it stops listening and ends the connections it had open, and it comes back when you do, at the laptop's new address if DHCP gave it one.

Pair a browser by running `lemonaid grove pair` on the laptop while `serve --lan` runs. The first run records this network's router as home; on another network it refuses, and after a router change `pair --new-home` records the new one. With the `pair` extra (`uv tool install 'lemonaid-inbox[pair]'`), it prints a QR code for a phone, which opens the laptop's address rather than its `.local` name since many phones can't look that name up, and a link and a code such as `BCDF-GHJK` to type on a computer. A browser stays paired to the address it paired at, so a device paired by address pairs again if the laptop's address changes. Either pairs one browser, once, within 5 minutes, and a new `pair` cancels the last code, as do five wrong codes in a row. The QR code's link carries its code after `#`, which a browser never sends to a server, and the page removes it from the address bar before using it.

A paired browser keeps an `HttpOnly`, `SameSite=Strict` cookie, which stays good until the browser goes 7 days without using the grove; `pair --lasts <days>` sets another time for the browser that code pairs. The laptop keeps only each cookie's SHA-256 hash, in `grove-pairing/devices.json` beside the inbox database. `lemonaid grove devices` lists the paired browsers, and `lemonaid grove devices revoke <id>` (or `--all`, for a lost phone) unpairs them. A device that is unpaired or expires gets no more push notifications either. An unpaired browser is sent to `/pair`, where it can type a code.

`serve --pair` asks for pairing on the tailnet too, where it is off by default because the tailnet already says who can reach the server. A device paired there can be given a long life, such as `pair --lasts 365`; Chrome keeps no cookie past 400 days. A phone that turned push notifications on before pairing gets them again once its settings page has been opened after pairing. There, pass `pair --url` if browsers reach the grove at another address than the one it listens on, such as a `tailscale serve` address.

##### HTTPS on the home network

`serve --cert grove.crt --key grove.key` serves HTTPS, which keeps the cookie off the Wi-Fi (it is then marked `Secure`) and lets a phone install the grove as an app. lemonaid makes no certificates. Make a certificate authority that can vouch only for the laptop's own names, so that its key could not be used to impersonate any other site to your phone, and sign the grove's certificate with it. With the laptop's `.local` name (`scutil --get LocalHostName`, plus `.local`), its address, and the home subnet in place of `laptop.local`, `192.168.1.20` and `192.168.1.0`:

```sh
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout ca.key -out ca.crt -days 3650 \
  -subj "/CN=Grove home CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -addext "nameConstraints=critical,permitted;DNS:laptop.local,permitted;IP:192.168.1.0/255.255.255.0"
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout grove.key -out grove.csr -subj "/CN=laptop.local"
printf 'subjectAltName=DNS:laptop.local,IP:192.168.1.20\nextendedKeyUsage=serverAuth\nkeyUsage=critical,digitalSignature\n' > grove.ext
openssl x509 -req -in grove.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out grove.crt -days 825 -extfile grove.ext
lemonaid grove serve --lan --cert grove.crt --key grove.key
```

Each device that opens the grove trusts `ca.crt` once. On an iPhone, AirDrop or mail it to the phone, install the profile in Settings, then turn on full trust for it under General, About, Certificate Trust Settings. On Android, install it under Security, Encryption and credentials. On a computer, add it to the system's trust store (Firefox keeps its own unless told to use the system's). The laptop itself never needs to trust it. 825 days is the longest an Apple device accepts for a server certificate; reissue `grove.crt` from the same CA when it runs out, and no device needs to trust anything again. `ca.key` is needed only for that, so it can be kept offline.

#### Vault links on each device

A brief's note links name the note's vault by its name on the server (`obsidian://open?vault=trove&file=...`), so they open on any device whose Obsidian has a vault of that name. A device that calls the vault something else, or doesn't have it, says so on the `/vaults` page (*Vaults* on the settings page): a name there replaces the server's in every link that device's pages show, and "not here" shows the vault's links as plain text. The page lists the vaults in the server's `[brief] vaults`. Each browser keeps its own names, for that grove's address, as the grove window does. To set up a device in one step, open `/vaults?trove=My%20Trove&work=-` there, with each vault the device names otherwise; `-` means not here, and an empty name goes back to the server's.

#### Push notifications on a phone

The grove installed as an app can tell your phone when a lemon has something new for you, even with the app closed. It is off on every device until you turn it on there: open the settings page (the gear at the top of the list of groups), switch on *On for this device*, allow notifications when the browser asks, and *Send a test* to check. It needs the HTTPS address (above), and the server needs the `push` extra (`uv tool install 'lemonaid-inbox[push]'`, or `[openclaw,push]`) and a way out to the internet, to reach the browser's push service.

A lemon notifies when it goes unread in the inbox, or reports again while still unread; a change of Status alone doesn't. A notification shows the lemon's emoji and name, with the start of its last reply as its text, and buzzes as urgent for `alert`. A lemon notifies at most once a minute, and a new notification replaces its last one. Tapping it opens the lemon's page in the app. Opening a lemon's page marks it read, in the inbox as well, and clears its notification; while its page is open on the phone, it doesn't notify. A lemon read anywhere else, such as in the desktop inbox, has its notification cleared from the phone too, or when the app next opens if the phone was off. On an iPhone, only opening the app clears it: Safari drops a subscription whose pushes don't show a notification.

The server keeps its signing key and the devices that turned notifications on in a `push` directory beside the inbox database (`~/.local/share/lemonaid/push`, or beside `LEMONAID_DB`). Switching a device off forgets it, and so does the push service refusing it.

The pages have a prefix key of their own, backtick by default. Pressing it twice goes back to the grove from anywhere, a text box included (on a phone, to the list of groups, and from a group up to that list), and from the grove back to the lemon you last had open, as Backspace or Escape closing the grove does; the prefix and then `b` focus a lemon's brief (on a phone, its tab), so the arrow keys scroll it; the prefix and then `h` type a backtick. `[web]` in the config sets all four keys; see [config.md](config.md#web).

To find out afterward why a page misbehaved, read `~/.local/state/lemonaid/logs/web-grove.jsonl` on the server: one JSON line per event each page reported (its screen size and browser, its errors, keys pressed outside text boxes, touches, jumps, the views it saved) and per call that failed, ran slow or changed something. What you type to a lemon is never written there. The server's own log is `/tmp/lemonaid.log` (`LEMONAID_LOG`).

Keep it running as a systemd user service, or for a try, `systemd-run --user lemonaid grove serve`.

To see every recent OpenClaw conversation in it, not only the sessions that registered, run `lemonaid openclaw observe` as well; see [openclaw.md](openclaw.md#every-conversation-in-the-grove).

## The grove window (macOS)

The grove can also open in a native window that covers your terminal's window, drawn in pixels rather than terminal cells: finer trees, smaller text, smooth zoom, and the grove's layout from the same `grove.json`. It is a second view of the grove, and the inbox and the terminal grove keep working as before.

![The grove window: the same four blocks drawn in pixels, with finer trees and smaller text](images/grove-window.png)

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

At first the window covers the terminal you summon it from, and hides once you choose a lemon. Drag its top bar to move it, or an edge to resize it, and leave it away from the terminal, say on another display: from then on it opens there, and stays up after you choose a lemon, giving the terminal the focus while the window stays in view. Move it back over the terminal and it covers the terminal again. The top bar says which: `over terminal`, or `floating`, which a click puts back over the terminal. Either way, after a jump it goes back to the whole grove. `Space`, or `esc` and `backspace` from the whole grove, go back to the terminal the same way, leaving a floating window up; `q` closes it.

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

- **The grove view** shows every block with each tree's tag under its trunk; a digit, or scrolling in, zooms into a block, where each tree's lemon list hangs under it with its tag as the title.
- **Choosing:** a click on a tree, or a letter in a block, switches the tmux client you summoned it from to the tree's first lemon and hides the window. A click on a lemon's row in a list, or `.`, the tree's letter and the lemon's place in a block (`.s1`, as in the terminal grove), switches to that lemon. Hover a tree for its lemons' cards. On a phone, a tap on a tree with more than one lemon opens it full screen, with a row for each lemon to tap; a tree with one lemon switches to it.
- **Searching:** `/` searches Brief-IDs, then sessions and names, as the terminal grove's does. Blocks without a match fade, the view zooms to the block when every match is in one, `↑`/`↓` choose a match and `enter` jumps to it.
- **Editing:** right-click a lemon's row or a tree to rename, snooze, archive, pin or unpin, move to another group, or [graft onto another lemon's tree](#grafting-a-lemon-onto-another-tree), or a block's ground to recolor it, give it an earlier or later number (it trades with the block beside it in the inbox's group order), or make it block 0 as the home group (block 0's menu gives it back its number); on a phone, tap the title above an open tree's rows for its block's menu: the terminal grove's select-mode edits, made by the same code. A right-click on a tree changes all its lemons. From the keyboard, `Tab` turns on select mode, as in the terminal grove: a block's digit, then a tree's letter for its first lemon, `.s1` for another, `$` and a letter for the whole tree, or `#` for the block opens the same menu beside it, where each edit's letter (`r s a p g t c`, as in the terminal) or `↑`/`↓` and `enter` chooses it. While it's on, each tree's title in a block shows `$` before its letter, as `$s`. `Tab` or `esc` leaves select mode, and `backspace` backs out to the view it began in, then leaves it.
- **Gardening:** zoomed into a block, drag a tree to move it; its lemon list goes with it, so you can see what it would cover. The drop rule is `grove plant`'s, asked on every grove unit you pass: the tree is ringed green where it may stand and red where it may not, with the reason at the bottom. The packhouse's bays stay in order. Drag a bare tree to move it, or off its block's ground to clear it, as in the terminal grove: it is ringed amber, and drawn faint, where letting go would clear it.
- **Blocks:** in the grove view, drag a block or open ground (the dashed outline a group that ended leaves) to move it, or an edge or corner to resize it. The terminal grove's rules decide where it may go, and its outline shows green or red as you drag, with the reason at the bottom.
- **Keys:** `esc` cancels a drag. `esc` or `backspace` backs out of a block, then goes back to the terminal (in a browser, its back button backs out of an open tree, then a block, but never leaves the page), as `Space` (the summon key's own key) does from anywhere: over the terminal, the window hides, and floating, it stays up. `q` closes the window. `-` and `+` make the labels smaller or larger in the view you're in. `.` puts the grove view back to its fit, and `.` twice does so in a block. `?` lists the keys for the view you're in. `U` (the inbox's `usage_view` key) shows the usage table in a box. Holding `;` (the terminal grove's `grove_flip_key` and `grove_flip`) shows each lemon's PRs, branch, model and age in a block, where a click on a PR number opens it, and each tree's mid-turn lemons, fullest context and latest report on its tag in the grove view. Labels and the packhouse share one text size, which follows the zoom between a smallest and a largest size. Zoomed far out, each tag shows only its key; zoomed far in, the text stops growing while the trees do, so the labels spread apart.
- **Remembering:** the whole grove and each block keep their own last pan and zoom for each size of window, so a laptop's screen and a monitor keep their own; at a size the window hasn't had yet, a view starts from the nearest size's, with the same middle and zoomed as far past its fit. A summon always opens on the whole grove. These and the label sizes are kept in `grove-window.json` beside `grove.json`, across restarts.
- **Looks:** the top bar is the terminal grove's: the lemon and tree counts and the status chips. The window is solid by default; `grove_window_opacity` under `[tui]` (see [config](config.md)) lets your terminal show through it. Mid-turn lemons and their tags pulse, as in the terminal grove. Each lemon's emoji follows its key in its list, and a pinned lemon is marked at the left of its row, and of its tree's tag when it's the tree's first.

The window only reads the grove, every 3 seconds, and writes it only when you drop a tree, a bare tree or a block.

### Another machine's grove

```sh
lemonaid grove window remote http://grove-host:8770/
```

opens the web grove another machine serves (`lemonaid grove serve`, above) in a window of its own. It shows that server's own pages, as a browser does, so it always matches the server's version and look. Gardening there changes that machine's grove, and the window redraws as soon as its server says the grove changed. Opening a lemon shows its page in the same window, and going back (its `grove` link, or the prefix key twice) returns to the grove as you left it. A chat room or PR a page links to opens in your browser.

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
