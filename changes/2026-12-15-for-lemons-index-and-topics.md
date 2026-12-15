# Minor

#### Changed

- **`lemonaid for-lemons` prints an index, and `lemonaid for-lemons <topic>` one topic.** It used to print the whole guide, which `lemonaid for-lemons --all` now does; a script that reads the plain command's output needs `--all`. `--path` still prints the file's location.
- **The guide is shorter.** It no longer repeats what each command's `--help` says, and how lemonaid carries out a handoff moved to `docs/handoff.md`.
- **Help for `lemonaid grove`, `lemon parent` and `brief children` says that a parent link doesn't move a lemon on the grove map,** and names `grove graft`, which does.
