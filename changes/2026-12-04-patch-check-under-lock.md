# Patch

#### Fixed

- **The inbox no longer crashes when its Claude patch check finishes while another process holds the database locked.** The check now redraws only the status line instead of re-reading the database.
