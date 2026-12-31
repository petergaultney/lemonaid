# Patch

#### Fixed

- **`lemon end` ends a Claude lemon whose shell moved to another directory.** A `cd` in a Bash call changes the directory lemonaid records, and `lemon end` refused when it differed from the pane's. A dead pane now gets its own message.
