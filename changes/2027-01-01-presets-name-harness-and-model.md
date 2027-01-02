# Minor

#### Added

- **A preset can say which harness its program starts.** Set `harness = "claude"` and `command = "claude-patched"`, and lemonaid starts the wrapper as it starts `claude`, whatever the program is. Presets that put the program in `harness` keep working.
- **`--model` and `--effort` on `place open`, `lemon start`, `lemon presets show` and `brief handoff`** replace the preset's own, so one preset serves every model. The inbox's `Alt+h` handoff asks for them too.
