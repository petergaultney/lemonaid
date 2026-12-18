# Patch

#### Fixed

- **A message sent to a Claude lemon while it was working shows once on its stand page.** Claude records such a message only as a queued attachment, which the page never read, so its copy of the send stayed unmatched and claimed the next identical message's record, leaving that one shown twice.
