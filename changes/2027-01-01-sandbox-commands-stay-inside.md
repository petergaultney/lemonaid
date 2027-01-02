# Patch

#### Fixed

- **A command run through `scripts/sandbox` no longer acts on your real lemons, places or PO boxes.** `lemon end`, `restart` and `move` refuse a lemon started outside the sandbox, `place` commands create and release nothing outside it, `lemon move` records no trust in your Claude config, and no PO box folder or OpenClaw gateway of yours is written to. To try places or PO boxes in a sandbox, put a root or folder under `.z/sandbox/` in its config.
