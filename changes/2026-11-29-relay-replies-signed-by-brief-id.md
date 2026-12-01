# Minor

#### Added

- **`lemonaid relay-comments reply` and `comment` write Relay Comments signed as the lemon running them.** The block's `author` is the lemon's signature and its `authorId` its Brief-ID, and a lemon lemonaid can't identify is refused rather than signed under another name. Each thread in a wake ends with its `reply:` command.
- **A wake warns about Relay Comments signed with a name their id doesn't match,** such as a person's name on a block Relay didn't write, or a person's id under another name.
- **`lemonaid <plugin> <args>` runs a document plugin's own commands,** as it already did for watch sources.

#### Changed

- **A lemon's Relay replies count as its own by their Brief-ID,** current or rerolled, so a lemon whose name changed isn't woken on its old replies.
- **Relay Comments skips example blocks inside Markdown code.**
- **`brief id --json` names the lemon's channel when it has no brief.**
