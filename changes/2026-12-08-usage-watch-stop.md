# Patch

#### Fixed

- **`lemonaid watch stop --self usage` stops your `lemonaid usage --watch`.** It registers as a `usage` waiter. Without a lemon identity it does not register, and it prints that on stderr.
