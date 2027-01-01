# Patch

#### Fixed

- **A new Codex lemon on the shared daemon gets the always-loaded docs at its start.** Its thread's first event is a resume, which the SessionStart hook took for a history that already held them. A Codex thread with no recorded start gets them once at its next resume, even if it already holds them.
