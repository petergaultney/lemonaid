# Patch

#### Fixed

- **Waking the computer no longer tells lemons GitHub is unreachable.** `[watch] github_debounce` now counts only time the computer is awake, and an outage not yet reported starts over when the computer sleeps for over 30 seconds, so the failed reads of brief wakes overnight no longer add up to a notice.
