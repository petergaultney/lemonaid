# Patch

#### Fixed

- **A waiter stopped just after it starts says why it stopped.** `lemonaid watch stop`, or another process's SIGTERM, could reach a waiter that had registered but not yet set up its handler, so it died without the stop message and with a signal instead of exit code 143.
