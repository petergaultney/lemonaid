# Patch

Lemonaid's OpenClaw plugin sets `OPENCLAW_SESSION_KEY` on each command a session runs, so `--self` finds an OpenClaw lemon without `lemonaid openclaw register`, whatever model runtime the session uses. Run `lemonaid openclaw plugin install` again to pick it up.
