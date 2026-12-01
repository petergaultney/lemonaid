# Patch

#### Fixed

- **A scout host started inside a systemd service now gets the same startup wait as any other.** Restore and `watch --self --push` waited for a starting host only when they had started it as a plain process, so under systemd they could still give up on a host that was slow to start.
