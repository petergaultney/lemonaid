# Patch

#### Fixed

- **`Tab` select mode takes a `,` before a tree's letter, in the terminal grove and the grove window.** Both used to drop the comma, so the letter chose a different tree.
- **A key that chooses or does nothing now leaves select mode and says so.** The next key can't pick a tree for an edit; a half-typed block number, or a block that moves mid-choice in the window, ends it the same way.
