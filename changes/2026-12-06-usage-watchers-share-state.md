# Patch

#### Fixed

- **Several `lemonaid usage --watch` processes can run at once.** Each save of the alert record now writes its own temporary file. A watcher used to crash with `FileNotFoundError` when another watcher renamed the shared `alerted.tmp` first.
