# Minor

#### Changed

- **`[tui.group_colors]` is gone: a group's color is saved in the database, with `lemonaid group color` or `C` in the inbox.** The first run copies any colors the table gave to groups that exist and have none saved, and then the table is ignored; a color for a group that doesn't exist yet is not carried over. If the config can't be read at that moment, the colors are not imported and a warning says to set them with `lemonaid group color`.
