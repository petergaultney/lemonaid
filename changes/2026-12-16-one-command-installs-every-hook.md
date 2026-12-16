# Minor

#### Added

- **`lemonaid hooks install` adds every Claude Code hook the inbox needs.** Registering a session when it starts, and marking it working or needing you, used to take `lemonaid claude hooks` and JSON pasted by hand. Run `lemonaid hooks install --harness claude` to add any you're missing; hooks you already pasted are left as they are.
- **`lemon start` and `place open` start `claude` when the config names no preset or template.** A config that has presets but no default still has to name one, and the error now says how.

#### Changed

- **`hooks install` says what each hook is for** instead of printing its shell script, in `--dry-run` too.

#### Fixed

- **`lemonaid tmux doctor` no longer takes another tool's SessionStart hook for lemonaid's.**
- **Uninstalling hooks keeps a hook of yours that shares a settings entry with one of lemonaid's.** It used to remove the whole entry.
