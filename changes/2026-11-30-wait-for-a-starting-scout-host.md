# Patch

#### Fixed

- **Restore and `watch --self --push` no longer give up on a scout host that is still starting.** On a slow machine the host could take longer than the 3s grace to start, so restore prompted a lemon whose scout was about to run, and `watch --self --push` reported it not started.
