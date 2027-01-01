"""One-time pairing codes. `stand pair` issues one at a time: a long code for a QR and a short one
to type, either of which pairs one browser, once, before it expires. Only their hashes are kept."""

import dataclasses
import hashlib
import hmac
import secrets

from . import devices, store

EXPIRES_SECONDS = 5 * 60
WRONG_LIMIT = 5  # wrong codes in a row before the pending code is cancelled
_FILE = "pending.json"
_TYPED_LETTERS = "BCDFGHJKLMNPQRSTVWXZ"  # RFC 8628's: no vowels, so no words, and none look alike
_TYPED_LENGTH = 8


@dataclasses.dataclass(frozen=True)
class Issued:
    long: str
    typed: str  # shown as XXXX-XXXX
    expires: float


@dataclasses.dataclass(frozen=True)
class Spent:
    label: str  # "" lets the server name the device from its browser
    lasts: float  # how long the device it pairs stays paired unused, in seconds
    view_only: bool = False


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _normal(code: str) -> str:
    """A typed code as it was issued, however it was typed; a long code is unchanged."""
    squeezed = "".join(code.split()).replace("-", "")
    return squeezed.upper() if len(squeezed) == _TYPED_LENGTH else code.strip()


def issue(
    now: float, label: str = "", lasts: float = devices.LASTS_SECONDS, view_only: bool = False
) -> Issued:
    """A new code, which replaces any still pending. *label*, *lasts* and *view_only* are the
    device's it pairs (`Spent`)."""
    typed = "".join(secrets.choice(_TYPED_LETTERS) for _ in range(_TYPED_LENGTH))
    issued = Issued(secrets.token_urlsafe(16), f"{typed[:4]}-{typed[4:]}", now + EXPIRES_SECONDS)
    with store.changing(_FILE) as pending:
        pending.clear()
        pending.update(
            hashes=[
                (devices.VIEW_ONLY if view_only else "") + _hash(code)
                for code in (issued.long, typed)
            ],
            expires=issued.expires,
            label=label,
            lasts=lasts,
            view_only=view_only,
            wrong=0,
        )
    return issued


def redeem(code: str, now: float) -> Spent | None:
    """The pending code's device, if *code* is it and it hasn't expired, which spends it. The last
    of too many wrong codes cancels the pending one."""
    with store.changing(_FILE) as pending:
        view_only = bool(pending.get("view_only"))
        tried = (devices.VIEW_ONLY if view_only else "") + _hash(_normal(code))
        hashes = pending.get("hashes", [])
        if now < pending.get("expires", 0) and any(hmac.compare_digest(tried, h) for h in hashes):
            spent = Spent(
                str(pending.get("label", "")),
                float(pending.get("lasts", devices.LASTS_SECONDS)),
                view_only,
            )
            pending.clear()
            return spent

        pending["wrong"] = pending.get("wrong", 0) + 1
        if pending["wrong"] >= WRONG_LIMIT:
            pending.clear()
        return None
