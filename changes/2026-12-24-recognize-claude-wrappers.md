# Patch

#### Fixed

- **A preset whose `harness` is a wrapper script around `claude` starts as Claude does.** `lemon start` and `place open` now give it the docs of its docs mode, its title as `--name`, and `--` before the first prompt. The script counts, whatever its name, when it is a shell script whose last command is `exec claude "$@"`.
