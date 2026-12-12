# Patch

### Changed

- An OpenClaw doc waiter no longer tells the lemon it wakes how to reach the user, so the lemon's own instructions decide. The prompt used to send anything outside the document to `agent:main:main`, a session that may not reach the user at all. `--hq-session` is still accepted, for waiter units started before this release, and does nothing.
