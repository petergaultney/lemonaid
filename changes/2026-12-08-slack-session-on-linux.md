# Minor

#### Added

- **`lemonaid-slack` keeps its session on Linux.** It uses the Secret Service when a desktop keyring answers and otherwise a mode 0600 file in its state directory. Sign in on a Mac, then copy the session with `lemonaid slack export | ssh <host> lemonaid slack import`.
