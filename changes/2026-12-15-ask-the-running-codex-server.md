# Patch

#### Fixed

- **lemonaid no longer keeps starting `codex app-server`.** `lma` started one every 30 seconds to read the rate limits for its usage figure, and each prompt to a Codex lemon started one to check its thread's name; both now use what the scout host's running server last read, up to about a minute old.
