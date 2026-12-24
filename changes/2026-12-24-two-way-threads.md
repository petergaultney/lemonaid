# Minor

#### Added

- **Reply in a brief's threads.** `R` in a brief view, or *Reply* on the stand, adds to a thread and sends it to the lemon, which owes a reply again.
- **A lemon can start a thread, with `lemonaid brief ask --self -`.** A `Needs` bullet points to it, and answering that bullet replies in the thread. The lemon's turn can end while it waits for you.
- **A lemon can settle a thread that needs nothing more from it, with `lemonaid brief settle --self <number> "<why>"`.** The thread is collapsed and kept until you delete it, and your next reply opens it again.
- **Start a chat message with `t:` to save it as a thread in the lemon's brief,** where the lemon replies. It works in Claude Code and Codex with lemonaid's hooks installed.
- **Each thread says whose move it is:** *No answer yet*, *Waiting for you* or *Settled*.
- **"Codex thread" names Codex's conversations** in messages and docs, so "thread" alone means one in a brief or document.

#### Changed

- **The stand outlines the thread you selected,** so it is clear which one the keys act on.

#### Fixed

- **A renamed lemon's replies in its threads stay its own.** They now take its new name with it.
