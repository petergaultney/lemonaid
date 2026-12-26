"""How each harness's lemons read their mailboxes."""

from .claude import mail as claude
from .codex import mail as codex
from .mail import Mail
from .openclaw import mail as openclaw


def _every() -> dict[str, Mail]:
    return {"claude": claude.MAIL, "codex": codex.MAIL, "openclaw": openclaw.MAIL}


def of(channel: str) -> Mail | None:
    """None for a harness that lemonaid can't tell reads its mailbox."""
    name, colon, _ = channel.partition(":")
    return _every().get(name) if colon else None


def held() -> dict[str, str]:
    """`Mail.held` of every harness together."""
    return {channel: why for mail in _every().values() for channel, why in mail.held().items()}
