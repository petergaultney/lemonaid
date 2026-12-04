# Minor

#### Added

- **The `review` status is now `outside`, and names who has the next move.** `brief check` and `brief status` refuse `outside` unless `### Waiting on` has a bullet such as `Caleb: changes on #674`; the inbox and `brief show` print `outside · Caleb`. `review` is still accepted and read as `outside`, including in `summary_open` and `[[brief.statuses]]`.
- **`lemonaid brief reparent CHILD --to BRIEF` hands a child to another lemon.** It rewrites the child's parent link and brief, and tells the child and the new parent.

#### Changed

- **`lemon end` refuses a lemon with live children** until each is reparented, or you pass `--orphan-children`.
