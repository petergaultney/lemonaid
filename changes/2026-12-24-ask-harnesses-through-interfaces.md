# Patch

#### Changed

- **lemonaid's code for Claude, Codex and OpenClaw is separated by harness**, so supporting another one takes fewer changes. The installed hooks are the same, so you don't need to run `lemonaid hooks install` again or trust them again in Codex.

#### Fixed

- **`lemonaid watch --self --push --channel codex:<id>` starts a Codex scout when run outside Codex.** It used to look for a Claude session.
- **`lemonaid watch --self --status --channel codex:<id>` reports on the lemon it names**, not on the one whose session runs the command.
