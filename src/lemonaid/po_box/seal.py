"""Signed PO box mail: the headers a signature covers, and the message text that carries it.

A signed message adds `To:`, `Signed-By: github:<login>` and a one-line `Signature:` to the
usual headers. The signature covers the message ID (its file name), every header but itself,
and the body, so a message can't be moved to another box, renamed or edited without breaking it.
"""

import datetime
from dataclasses import dataclass
from pathlib import Path

from .. import po_box_config
from . import sshsig

SIGNED = ("From", "Reply-To", "To", "Sent", "Signed-By")
SIGNATURE = "Signature"
_VERSION = "lemonaid-po-box-message-v1"


@dataclass(frozen=True)
class Signer:
    github: str
    key: Path  # a public key whose private half is in ssh-agent


@dataclass(frozen=True)
class Parsed:
    headers: dict[str, str]
    body: str
    repeated: bool  # a header appears twice, so a reader and the signature could disagree


def signer(config: po_box_config.PoBoxConfig) -> Signer | None:
    if not (config.github and config.signing_key):
        return None

    return Signer(config.github, config.signing_key)


def payload(message_id: str, headers: dict[str, str], body: str) -> bytes:
    lines = [
        _VERSION,
        f"ID: {message_id}",
        *(f"{name}: {headers.get(name, '')}" for name in SIGNED),
    ]
    return ("\n".join(lines) + "\n\n" + body).encode("utf-8")


def text(
    message_id: str,
    sender: str,
    reply_to: str,
    to: str,
    body: str,
    by: Signer,
    now: datetime.datetime,
) -> str:
    """A signed message, ready to write as `<message_id>.md`. Raises sshsig.SigningError."""
    headers = {
        "From": sender,
        "Reply-To": reply_to,
        "To": to,
        "Sent": now.isoformat(timespec="seconds"),
        "Signed-By": f"github:{by.github}",
    }
    body = f"{body.rstrip()}\n"
    signature = sshsig.sign(payload(message_id, headers, body), by.key)
    lines = [f"{name}: {value}" for name, value in headers.items() if value]
    return "\n".join([*lines, f"{SIGNATURE}: {signature}", "", body])


def authenticated(parsed: Parsed) -> str:
    """The message as its signature covers it: the signed headers and the body, nothing else."""
    lines = [f"{name}: {parsed.headers[name]}" for name in SIGNED if parsed.headers.get(name)]
    return "\n".join([*lines, "", parsed.body])


def parse(message: str) -> Parsed:
    head, _, body = message.partition("\n\n")
    headers: dict[str, str] = {}
    repeated = False
    for line in head.splitlines():
        name, colon, value = line.partition(":")
        if not colon:
            continue

        repeated = repeated or name in headers
        headers.setdefault(name, value.strip())
    return Parsed(headers, body, repeated)
