# Patch

#### Fixed

- **A lemon is woken once for a change, not twice.** A change delivered just as the watcher stopped its detectors could be counted as undelivered and delivered again in the next batch.
