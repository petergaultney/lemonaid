# Patch

#### Fixed

- **The usage view opens at once.** It draws the last usage figures the inbox read, then refreshes them, instead of waiting on a fresh Codex query. A header refresh and the view's own read no longer each start a Codex query.
- **The grove's usage box opens at once too,** in the native window and in browsers. It shows the last figures, or a loading line, while the new read runs.
