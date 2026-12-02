# Patch

#### Changed

- **`reap.log` says when each teardown ran and who asked for it.** Each `--- tossing` and `--- done` line starts with a timestamp, and the `tossing` line names the requester as `place log` records it (lemon, or person at a terminal, with its pid and tty).
