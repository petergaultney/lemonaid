# Patch

#### Fixed

- **A preset whose `harness` is a wrapper script around `claude` starts as Claude does.** `lemon start` and `place open` now give it the docs of its docs mode, its title as `--name`, and `--` before the first prompt. The script counts, whatever its name, when it is a shell script whose last command is `exec claude "$@"`.
- **A doc's `command` trigger sees a command inside `$(...)` or backticks.** `B=$(lemonaid brief new ...)` now delivers the docs that `lemonaid brief new ...` does; text in single quotes, comments and quoted heredocs still doesn't.
