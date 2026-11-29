# Patch

#### Fixed

- **An OpenClaw agent's main session that only heartbeats have run in is no longer a lemon.** A conversation now counts from its last message from someone, which a heartbeat or cron turn doesn't move, so a heartbeat neither adds a lemon nor brings back one you archived.
- **A one-room OpenClaw agent's main session is named `<agent> - main`,** so it no longer shares its name with the agent's room lemon.
