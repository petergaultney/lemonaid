# Minor

#### Removed (backward incompatible)

- **Backward incompatible: pith has moved out of lemonaid, into its own repository as [marj](https://github.com/calebgregory/marj).** lemonaid no longer installs a `pith` command or the `lsp` extra, so a setup that runs `pith` (the document plugin, the inbox opener, the review-guide skill's source) or installs `lemonaid-inbox[lsp]` stops working after this upgrade. To keep your review comments working, install marj and change pith's commands in lemonaid's config to marj's (`marj doc-plugin`, `marj editor open`, `marj skills-dir`); marj's README has the rest of the move. Keep the document plugin's `name = "pith"`: watchers remember which comments they have reported under that name, and a renamed entry reports every unanswered comment once more. The comment format is unchanged.
