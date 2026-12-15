# Patch

#### Fixed

- **A message the OpenClaw gateway refuses now says why.** When the gateway turned down a call, such as a message to an archived session, lemonaid asked again through the `openclaw` CLI and then reported only "exited 1", because the CLI prints the gateway's error as JSON on stdout. It now reports the gateway's own error, such as "Session ... is archived", and doesn't repeat a refused call.
