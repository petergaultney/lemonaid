# Patch

#### Fixed

- **A PO box notice names the file where the message is kept.** A notice for mail held back, forged, too large or not UTF-8 named the message's path in the inbox, which it had already left for `inbox/read/`; a box that closes now keeps such files in `inbox/read/` too.
