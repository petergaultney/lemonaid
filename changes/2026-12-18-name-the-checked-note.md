# Patch

- **The stand names the note it checked when a document plugin writes a comment.** A `write-comment` request now carries the note's device, inode and vault folder, so a plugin can refuse a note replaced after the stand checked it.
