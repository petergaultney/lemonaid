# Minor

#### Added

- **pith: review comments kept in the file they are about** ([docs/pith.md](../docs/pith.md)). Anchor markers in the body and an append-only section of JSON lines at the end of a Python or Markdown file hold threaded comments. `pith comments` lists, adds, replies to, resolves and strips them; `pith lsp` is a language server for them, with an nvim client (`pith editor nvim-path`), and `pith editor open` opens a file in that editor. pith ships in this package but imports nothing from lemonaid: it is a document plugin (`pith doc-plugin`, listed before `relay-comments` in `[[watch.doc.plugins]]`), so a lemon's doc waiter wakes for your comments, and a lemon's replies show under it in the inbox through `inbox add --under`, until you read them. Its settings are `[plugin.pith]` in lemonaid's config, and its `review-guide` skill comes from `[[skills.sources]]` with `command = "pith skills-dir"`. Install with the `lsp` extra, `lemonaid-inbox[lsp]`.
