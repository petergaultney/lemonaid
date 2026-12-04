# Minor

#### Added

- **Codex lemons can run on Codex's shared daemon, so the Codex app can reply to them.** A Codex preset that passes `--remote unix://` gets its thread created on the daemon by lemonaid, which matches the lemon's hooks to its pane by thread. See [Lemons on Codex's shared daemon](docs/codex.md#lemons-on-codexs-shared-daemon). A new lemon's thread there asks for the `workspace-write` sandbox unless its line or Codex's config picks one, so Codex saves its folder's trust itself and a new worktree doesn't stop at the trust prompt; its terminal's line gets the same sandbox, so a lemon in a folder outside any git repository doesn't run read-only. lemonaid refuses to start or move such a lemon into a folder that Codex's config doesn't trust, and names the folder. A move or `lemon restart --onto-daemon` also refuses a folder with no trust entry of its own, whose new terminal might wait at Codex's trust prompt, unless given `--interactive`. A lemon on a daemon that was started from inside a Claude session acts as itself with `--self` and in the audit log and messages, rather than as that Claude session. `lemon end` and `place toss` interrupt any turn such a lemon's thread is running on the daemon, so the lemon doesn't go on working there after its place is gone.
- **`lemonaid lemon restart --onto-daemon`, and `alt+d` in the inbox, move a running `--no-daemon` Codex lemon onto the daemon** in its own pane, on the same thread. The inbox marks such lemons with a dim `⊘`, and the new `lemonaid lemon ls` lists them as `own server`.

#### Changed

- **`lemon restart` keeps the model and effort the live process was started with**, as restore already did.
- **A lemon that was read when `lemon restart` (or `--onto-daemon`) resumed it is asked to end that turn with `(quiet)` if nothing is waiting**, so with `(quiet)` in `[inbox] auto_read` it stays read, as `lemonaid restore` already asked.
- **lemonaid now depends on `websockets`**, which it uses to talk to Codex's daemon.
