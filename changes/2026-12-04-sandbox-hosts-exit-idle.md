# Patch

A scout host started in a redirected home (a demo, a test, or a worktree's scratch database) now exits once it has no scouts or other work, instead of running for days because its session watcher counted as work. The home's next view starts it again. The live home's host is unchanged.
