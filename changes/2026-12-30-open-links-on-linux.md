# Patch

#### Fixed

- **An inbox row that opens a link or a document opens it on Linux too.** It always ran macOS's `open`; on Linux it now runs `xdg-open`, as the brief view does. When neither can open it, the inbox says so instead of offering to archive a session whose pane is gone.
- **`lemonaid terminal open-vault` says when the system couldn't open the note,** instead of ending in a traceback.
