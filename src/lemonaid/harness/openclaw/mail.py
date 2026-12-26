"""How an OpenClaw lemon reads its mailbox."""

from ..mail import Mail

MAIL = Mail(on_terminal=False)  # a session runs in its gateway
