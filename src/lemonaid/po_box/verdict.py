"""Whether a PO box message is verified, unverified or forged, and the line that says so.

Only signatures by trusted GitHub users are checked; anyone else's mail is unverified without
fetching their keys. A trusted user's signature that fails, or that was made for another box,
or a copy of a message already received, is forged, and its body is held back. A folder set to
hold unverified mail holds back unsigned and unverified mail too.
"""

import dataclasses
import datetime
import hashlib
import typing as ty
from collections import abc
from pathlib import Path

from .. import po_box_config
from ..brief import identity
from . import github_keys, key_pins, seal, sshsig

LABEL = "PO box mail, from a lemon on another machine."
REFRESH = datetime.timedelta(days=1)
RECHECK = datetime.timedelta(minutes=5)  # a failed check refetches a copy older than this

Kind = ty.Literal["plain", "unsigned", "verified", "unverified", "forged"]
Keys = abc.Callable[[str, datetime.timedelta], list[str] | None]  # login, max age -> keys
Verify = abc.Callable[[bytes, str, str, list[str]], bool]  # as sshsig.verify
Accept = abc.Callable[[str, list[str]], list[str]]  # login, its GitHub keys -> those to accept


@dataclasses.dataclass(frozen=True)
class Verdict:
    kind: Kind
    signer: str = ""  # the GitHub user the message says signed it
    reason: str = ""
    shown: str = ""  # for verified mail: only what the signature covers, to show in its place
    held: bool = False  # unsigned or unverified mail from a folder that delivers only verified mail
    note: str = ""  # the user's own words for unsigned or unverified mail that is delivered


Judge = abc.Callable[[Path, str], Verdict]  # a message's path in a PO box inbox, its text


def unjudged(path: Path, text: str) -> Verdict:
    return Verdict("plain")


def _addressed_to(to: str, owner: str, lemon_id: str) -> bool:
    to_owner, _, name = to.partition("/")
    return to_owner == owner and name in (lemon_id, identity.brief_name(lemon_id))


def _signed_by(
    parsed: seal.Parsed, message_id: str, login: str, keys: Keys, verify: Verify, accept: Accept
) -> Verdict | bool:
    """True when an accepted key of *login*'s signed it; False when a key they list on GitHub
    did but it awaits acceptance; otherwise the verdict."""
    data = seal.payload(message_id, parsed.headers, parsed.body)
    signature = parsed.headers.get(seal.SIGNATURE, "")
    known = keys(login, REFRESH)
    if known is None:
        return Verdict("unverified", login, f"{login}'s keys couldn't be fetched from GitHub")

    if verify(data, signature, login, accept(login, known)):
        return True

    fresh = keys(login, RECHECK)
    current = known if fresh is None else fresh  # an empty listing from GitHub is an answer
    if current != known and verify(data, signature, login, accept(login, current)):
        return True

    if not current:
        return Verdict("forged", login, f"{login} has no SSH keys on GitHub")

    if accept(login, current) != current and verify(data, signature, login, current):
        return False

    return Verdict("forged", login, f"it isn't signed by any of {login}'s GitHub keys")


def check(
    text: str,
    message_id: str,
    owner: str,
    lemon_id: str,
    seen: bool,
    trusted: abc.Collection[str],
    keys: Keys,
    verify: Verify,
    accept: Accept,
) -> Verdict:
    """*text* as it arrived in `owner/lemon_id`'s box; *seen*: a message by its name was received."""
    parsed = seal.parse(text)
    claimed = parsed.headers.get("Signed-By", "")
    if not claimed and seal.SIGNATURE not in parsed.headers:
        return Verdict("unsigned")

    login = claimed.removeprefix("github:") if claimed.startswith("github:") else ""
    if login not in trusted:
        if not po_box_config.LOGIN.fullmatch(login):
            return Verdict("unverified", "", "signed by a name that isn't a GitHub user name")

        return Verdict("unverified", login, f"signed by GitHub user {login}, who isn't trusted")

    if parsed.repeated:
        return Verdict("forged", login, "it repeats a header")

    signed = _signed_by(parsed, message_id, login, keys, verify, accept)
    if isinstance(signed, Verdict):
        return signed

    if not _addressed_to(parsed.headers.get("To", ""), owner, lemon_id):
        return Verdict("forged", login, f"it was signed for another box, not {owner}/{lemon_id}")

    if seen:
        return Verdict("forged", login, "it is a copy of a message already received")

    if not signed:
        return Verdict(
            "unverified",
            login,
            f"signed with a key {login} added on GitHub that hasn't been accepted yet",
        )

    return Verdict("verified", login, shown=seal.authenticated(parsed))


def heading(found: Verdict) -> str:
    if found.kind == "verified":
        return f"PO box mail signed by GitHub user {found.signer} (verified), from a lemon on another machine."

    note = f" {found.note}" if found.note else ""
    if found.kind == "unsigned":
        return f"PO box mail, unsigned, from a lemon on another machine: nothing shows who sent it.{note}"

    if found.kind == "unverified":
        return f"PO box mail, unverified ({found.reason}), from a lemon on another machine.{note}"

    return LABEL


def held_back(found: Verdict, path: Path) -> str:
    if found.held:
        what = "An unsigned message" if found.kind == "unsigned" else "An unverified message"
        return (
            f"{LABEL}\n\n{what} was held back: this folder delivers only verified mail."
            f" It waits unread at {path}, and arrives if the settings for this folder come to"
            " allow it.\n"
        )

    return (
        f"{LABEL}\n\nA message claiming to be signed by GitHub user {found.signer} was held back"
        f" as forged: {found.reason}. It is at {path}.\n"
    )


def policy(config: po_box_config.PoBoxConfig) -> str:
    """A digest of the settings `judge` reads, so held mail is judged again once they change."""
    settings = (
        sorted(config.trust),
        config.github,
        sorted(str(folder.root) for folder in config.folders if folder.hold_unverified),
        config.unverified_note,
        config.pin_keys,
    )
    return hashlib.sha256(repr(settings).encode()).hexdigest()[:16]


def judge(
    config: po_box_config.PoBoxConfig, local_mailbox: Path, fetch: github_keys.Fetch
) -> Judge:
    """How this machine judges PO box mail for the lemon whose mailbox is *local_mailbox*."""
    trusted = config.trust | ({config.github} if config.github else set())
    holding = {folder.root for folder in config.folders if folder.hold_unverified}
    if not (trusted or holding or config.unverified_note):
        return unjudged

    cache = github_keys.cache_dir()
    pins = key_pins.pins_dir()

    def accept(login: str, current: list[str]) -> list[str]:
        return key_pins.accepted(login, current, pins) if config.pin_keys else current

    def keys(login: str, max_age: datetime.timedelta) -> list[str] | None:
        now = datetime.datetime.now(datetime.UTC)
        return github_keys.keys(login, max_age, cache, fetch, now)

    checked: dict[tuple[str, str, str, tuple[str, ...]], bool] = {}  # a watcher judges every pass

    def verify(data: bytes, signature: str, login: str, known: list[str]) -> bool:
        key = (hashlib.sha256(data).hexdigest(), signature, login, tuple(known))
        if key not in checked:
            if len(checked) > 256:
                checked.clear()
            checked[key] = sshsig.verify(data, signature, login, known)
        return checked[key]

    def judged(path: Path, text: str) -> Verdict:
        card = path.parent.parent  # <root>/lemons/<owner>/<Lemon-ID>/inbox/<message>
        seen = (local_mailbox / "done" / path.name).exists() or (local_mailbox / path.name).exists()
        found = check(
            text, path.stem, card.parent.name, card.name, seen, trusted, keys, verify, accept
        )
        if found.kind not in ("unsigned", "unverified"):
            return found

        if card.parent.parent.parent in holding:  # <root>/lemons/<owner>/<Lemon-ID>
            return dataclasses.replace(found, held=True)

        return dataclasses.replace(found, note=config.unverified_note)

    return judged
