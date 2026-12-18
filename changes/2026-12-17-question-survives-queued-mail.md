# Patch

#### Added

- **`[watch.pr] no_wait_checks` keeps a status that waits on a person out of CI failures.** A failed or pending commit status matching one of its patterns counts as skipped. It is empty by default.

#### Fixed

- **A lemon's pending question stays on its stand page while mail arrives for it.** A message queued for the lemon used to count as the turn moving, which hid the question.
