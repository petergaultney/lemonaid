# Minor

#### Added

- **A lemon can run its own program over a Slack channel's events.** `lemonaid watch slack <channel> --filter <program> [--event reaction_added]` feeds the program each chosen message or reaction as a JSON line, and only the lines it prints wake the lemon. The program must be in the Slack filters folder, `[slack] filters_dir` (by default `~/.config/lemonaid/slack-filters/`), so a line in a brief cannot start any other program.
- **`lemonaid slack events <channel>...` (or `--all`) prints channels' messages, replies, edits and reactions as JSON lines, each with its channel's name,** and `lemonaid slack message <link>` reads the one message a link names. A `gap` record says when events may be missing.
