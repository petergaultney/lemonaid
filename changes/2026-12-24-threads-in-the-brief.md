# Minor

#### Added

- **Start a thread in a lemon's brief: ask it a question, and read the answer there.** `t` in a brief view, or *Start a thread* on the stand, adds your question to the brief's new `## Threads` and sends it to the lemon. Its Stop hook sends it back up to five times in a turn until it answers (once in OpenClaw; OpenCode can't be held).
- **Go to, collapse and delete threads.** `v`, `z` and `X` in the terminal, or the page's buttons, do it, and a collapsed thread is collapsed in every view.
- **Each side's words stand under their writer's name and the time,** in the brief and in both views, with yours shaded.
- **`lemonaid brief reply --self <number> -`** adds a lemon's reply. The brief's edit verbs refuse to remove a thread that has none.
- **The same keys work on a lemon's stand page,** alone or after the prefix key, which works from the message box too. `?` there lists the page's keys, as does a *?* button atop the brief.

#### Fixed

- **Two edits lemonaid makes to one brief at the same moment are both kept.** Before, one could overwrite the other with both reporting success.
