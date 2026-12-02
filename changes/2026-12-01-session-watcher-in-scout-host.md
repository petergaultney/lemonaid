# Minor

#### Fixed

- **A lemon whose pane is gone leaves the grove and the stand without `lma` open.** The session watcher, which archives ended lemons, marks lemons lost with their tmux server and starts automatic restores, ran only inside `lma`; it now runs in the scout host, and `lma`, the grove, the stand and `grove show` each start the host if none runs. A tossed place's lemons had stayed in the grove's ungrouped block after their briefs went to the attic.
