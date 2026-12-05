# Minor

#### Added

- **Codex lemons can run on Codex's shared daemon, so the Codex app can reply to them.** A Codex preset that passes `--remote unix://` gets its thread created on the daemon by lemonaid, which matches the lemon's hooks to its pane by thread. See [Lemons on Codex's shared daemon](docs/codex.md#lemons-on-codexs-shared-daemon). lemonaid refuses to start or move such a lemon into a folder that Codex's config doesn't trust, and names the folder.
- **`lemonaid lemon restart --onto-daemon`, and `alt+d` in the inbox, move a running `--no-daemon` Codex lemon onto the daemon** in its own pane, on the same thread. The inbox marks such lemons with a dim `⊘`, and the new `lemonaid lemon ls` lists them as `own server`.

#### Changed

- **`lemon restart` keeps the model and effort the live process was started with**, as restore already did.
- **lemonaid now depends on `websockets`**, which it uses to talk to Codex's daemon.
