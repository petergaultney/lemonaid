# Minor

#### Added

- **`S` in a block of the grove window swaps its lemon lists for short labels,** so a crowded block's names stay readable instead of covering each other. Each hangs right under its own tree. Reviewers become a count; `.` lists them again while you type a lemon's key. Each block remembers its choice, and none switches by itself.

#### Changed

- **A list's title in the grove window is its main lemon's row,** so each list is a row shorter, and every row shares its columns. The other lemons' status dots are gone, as their keys already have the status's color. The tree's place key is no longer beside the title; the tree's card still shows it.
- **A block's lemon lists show how long since each lemon reported** (`now`, `4m`, `2h`) where its context use was, in the grove window and the terminal grove. The context use is on the other page, while you hold `;`.

#### Fixed

- **A tree dragged in the grove window shows its list or label where a drop would put it.** Near a block's edge, a list used to slide over only after the drop.
- **The mark on a lemon left unread for hours is legible in the grove window,** where it was dark blue on black.
- **A tree's eleventh lemon and later ones show the keys that jump to them in the grove window,** `.s0a` rather than `.s10`, which jumped to the second lemon.
- **A tree in the grove can stand two rows closer to its block's bottom edge.** A drag there was refused while several rows of empty ground still showed under the tree's box in the grove window. In the terminal grove a tag may now hang just past the edge.
