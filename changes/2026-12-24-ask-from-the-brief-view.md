# Minor

#### Added

- **Ask a lemon a question from its brief, and read the answer there.** `t` in a brief view, or *Ask a question* on the stand, adds the question to the brief's new `## Q&A` and sends it to the lemon. Its Stop hook sends it back up to five times in a turn until it answers (once in OpenClaw; OpenCode can't be held).
- **Go to, collapse and delete answers.** `v`, `z` and `X` in the terminal, or the page's buttons, do it, and a collapsed answer is collapsed in every view.
- **`lemonaid brief answer --self <number> -`** writes a lemon's answer. The brief's edit verbs refuse to remove a question that has none.

#### Fixed

- **Two edits lemonaid makes to one brief at the same moment are both kept.** Before, one could overwrite the other with both reporting success.
