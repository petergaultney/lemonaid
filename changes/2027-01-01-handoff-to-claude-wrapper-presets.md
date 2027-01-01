# Patch

#### Fixed

- **`brief handoff --to` takes a Claude preset that runs a wrapper script**, such as one that patches Claude first. The script must end in `exec claude "$@"`, the same rule `lemon start` already uses.
