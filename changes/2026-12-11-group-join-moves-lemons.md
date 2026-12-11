# Minor

#### Changed

- **`lemonaid group join` moves lemons into a group,** out of every other group they were in, and `group create` with members moves them too. `group add` now refuses a lemon that is in another group unless you pass `--also`, so being in two groups is something you confirm. Existing memberships are unchanged.
