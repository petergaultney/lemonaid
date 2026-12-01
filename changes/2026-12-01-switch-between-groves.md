# Minor

#### Added

- **A browser can switch between groves in one window.** The settings page lists other groves by name and address; tap one there, hold the lemonaid icon on a phone page, or press the prefix and then `g` in the canvas. Each grove has a name and a colored dot you can edit there. A switch opens the other grove's own pages and carries the list along, so the grove it opens learns the way back and the name you gave it. See docs/stand.md.
- **`stand serve --color` gives a grove's icon and a phone's bar its own color,** so two groves installed as apps on one phone look different. The list of groups shows the grove's `--name` at its top.
- **`grove window remote` takes several addresses** and keeps a window per grove, one shown at a time; the prefix and then `g`, or the Groves menu, switches without reloading.

#### Changed

- **A paired grove asks again for a page another site's link opened,** so its `SameSite=Strict` cookie comes along and a paired browser isn't sent to pair again.
