# Minor

#### Added

- **`/` finds lemons on other machines' groves.** `lemonaid grove connect <address> [code]` connects a grove served by `lemonaid stand serve`, and searches in the inbox, the terminal grove, the grove window and the stand's canvas then list its lemons after this grove's; `enter` opens a lemon's page there. Nothing changes until you connect one.
- **`tab` on another grove's lemon shows its whole block:** that lemon is marked, the arrows choose another, its whole grove is a key away, and `tab` or `esc` goes back to the same search. You can look but not edit, and a grove that stops answering is shown as it was last seen, marked offline.

#### Fixed

- **Typing a search in the grove window keeps up on macOS.** Drawing a full grove took WebKit about 100 ms, twice for each key; it now takes about 17 ms, which also smooths panning, zooming and refreshes.
