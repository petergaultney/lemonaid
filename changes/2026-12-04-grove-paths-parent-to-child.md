# Minor

#### Added

- **The web and macOS grove can draw footpaths from a parent lemon's tree to its children's trees.** Paths heading the same way share ground until they fork, and a child in another block gets stepping stones. The `` ` `` key shows or hides them, and each window or browser keeps its own choice; `grove_window_paths = true` under `[tui]` turns them on by default.

#### Changed

- **A new tree stands near its parent lemon's tree** when that tree is in the same block, rather than near the lead's. Trees already placed never move.
- **A lemon whose parent's brief was archived counts and sorts under its nearest ancestor that still has a brief attached,** in the inbox and the grove. Before, it lost its place in the lineage.
