# Patch

#### Fixed

- **A doc's `command` trigger fires only on commands the lemon runs.** A script written inside a heredoc, a `#` comment or a quoted commit message could set off a trigger meant for a real command, delivering a doc the lemon didn't need or refusing a call it should have let through. A trigger that relied on matching text inside such a script stops firing there.
