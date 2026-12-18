# Minor

- A document plugin can write a comment from the stand into the file itself, with the new optional `write-comment` operation, so a plugin that holds a lock or routes writes to an open editor keeps doing so. A plugin without it gets the stand's write, as before.
