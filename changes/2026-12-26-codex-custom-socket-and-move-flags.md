# Patch

`lemonaid lemon start` works for Codex on a custom daemon socket (`--remote unix://PATH`): lemonaid no longer adds `--sandbox` there, which Codex refuses.

`lemonaid lemon move` keeps the flags the lemon was started with, such as `--model`, as `lemon restart` does.
