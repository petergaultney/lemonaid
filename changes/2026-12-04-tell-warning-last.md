# Patch

#### Fixed

- **`lemonaid tell ... 2>&1 | tail -1` now keeps the warning.** The message ID used to be written after the warning when output was piped, so `tail -1` showed only the ID; the ID is now written first and the warning last. Exit status is unchanged.
