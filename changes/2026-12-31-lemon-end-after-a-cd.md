# Patch

#### Fixed

- **`lemon end` and `lemon restart` accept a Claude lemon whose shell moved to another directory.** A `cd` in a Bash call changes the directory lemonaid records, and both refused when it differed from the pane's. A restart resumes in the recorded directory, as `lemon resume` does. A Recovery handoff and a handoff to OpenClaw no longer refuse such a lemon either.
- **A dead pane gets its own message** when `lemon end` or `lemon restart` refuses it.
