# Minor

#### Added

- **`lemonaid inbox write-ahead on` keeps commands and keys from stalling on `database is locked`.** It switches the inbox database to SQLite's write-ahead log, where reading and saving don't wait for each other; nothing changes until you run it. With it on, back the database up through SQLite rather than with `cp` (see `docs/recovery.md`).
