# Patch

#### Fixed

- **A busy or quiet start to a 7-day window no longer swings its typical-week projection.** Early in a window the typical week has seen only a small share of its usage, so a heavy weekend projected far past the cap; the window's level is now blended with the week before it, and `lemonaid usage --curve` reports how close each projection came to past windows' totals.
