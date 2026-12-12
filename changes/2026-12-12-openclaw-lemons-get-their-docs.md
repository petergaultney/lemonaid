# Minor

#### Added

- **OpenClaw lemons get their docs.** With `[docs] roots` set, lemonaid's OpenClaw plugin gives a session its packages at the turn that begins each context window, a `prompt` trigger's doc at the turn its message starts, and a tool call's triggered docs during that turn; a `before` trigger refuses the call once, as it does in Claude Code and Codex. Run `lemonaid openclaw plugin install` again after setting the roots.
- **A package or trigger can name a harness.** The `harness` key matches `claude`, `codex` or `openclaw`, so a doc can go only to the lemons that run in one, or with `not`, to every other.
- **`lemonaid skills install` writes an OpenClaw copy of each skill.** It goes to `~/.local/state/lemonaid/skills/openclaw/`, with no link, since OpenClaw loads the folders its `skills.load.extraDirs` lists; add that folder there once. The packaged skills tell an OpenClaw lemon how it is watched, in `<!-- harness: openclaw -->` sections, which overlays can use too.
