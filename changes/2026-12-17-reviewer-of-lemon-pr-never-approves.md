# Patch

- **A reviewer started with `--new-task --author LEMON` is told to hand its task to the author, not to set `approve`.** The review template gave it the teammate's-PR rule, so reviewers of lemons' PRs set `approve`; a teammate's PR (no `--author`) reads as before.
