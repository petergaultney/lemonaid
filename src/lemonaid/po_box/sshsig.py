"""SSH signatures for PO box mail, made and checked by `ssh-keygen -Y`.

Every signature is made in the `lemonaid-po-box` namespace, so it can't pass as an SSH login,
a git commit signature, or a signature for anything else, and theirs can't pass as one of ours.
Given a public key, `ssh-keygen` asks ssh-agent to sign, so lemonaid never reads a private key.
"""

import re
import subprocess
import tempfile
from collections import abc
from pathlib import Path

from ..log import get_logger

_log = get_logger("po_box.sshsig")

NAMESPACE = "lemonaid-po-box"
_TIMEOUT = 20  # seconds; a key that wants a passphrase or a touch fails instead of hanging
_ARMOR = ("-----BEGIN SSH SIGNATURE-----", "-----END SSH SIGNATURE-----")
_BASE64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_KEY = re.compile(r"(?:ssh|ecdsa|sk)-[A-Za-z0-9@.-]+ [A-Za-z0-9+/]+={0,2}")


class SigningError(Exception):
    pass


def public_keys(text: str) -> list[str]:
    """The `<type> <base64>` keys in *text*, one per line, dropping comments and anything else,
    so nothing but a key ever reaches an allowed_signers line."""
    return [
        " ".join(line.split()[:2])
        for line in text.splitlines()
        if len(line.split()) >= 2 and _KEY.fullmatch(" ".join(line.split()[:2]))
    ]


def _ssh_keygen(arguments: abc.Sequence[str], data: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["ssh-keygen", "-Y", *arguments, "-n", NAMESPACE],
        input=data,
        capture_output=True,
        timeout=_TIMEOUT,
        start_new_session=True,  # no terminal to prompt on
        check=False,
    )


def sign(data: bytes, key: Path) -> str:
    """The signature of *data*, as one line of base64. Raises SigningError."""
    try:
        kind = key.read_text(encoding="utf-8").split(maxsplit=1)[0] if key.suffix == ".pub" else ""
    except (OSError, UnicodeError, IndexError) as error:
        raise SigningError(f"can't read signing key {key}: {error}") from error
    if kind.startswith("sk-"):
        raise SigningError(
            f"{key} is a hardware key, which needs a touch for every signature;"
            " sign PO box mail with an ordinary key"
        )

    try:
        done = _ssh_keygen(["sign", "-f", str(key)], data)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SigningError(f"ssh-keygen couldn't sign with {key}: {error}") from error
    if done.returncode != 0:
        reason = done.stderr.decode("utf-8", "replace").strip()
        raise SigningError(f"ssh-keygen couldn't sign with {key}: {reason}")

    return "".join(
        line.strip()
        for line in done.stdout.decode("ascii", "replace").splitlines()
        if line.strip() not in _ARMOR
    )


def verify(data: bytes, signature: str, signer: str, keys: abc.Iterable[str]) -> bool:
    """Whether *signature* over *data* was made with one of *keys*, in this namespace."""
    allowed = [f'{signer} namespaces="{NAMESPACE}" {key}' for key in keys]
    if not allowed or not _BASE64.fullmatch(signature) or not signer.replace("-", "").isalnum():
        return False

    with tempfile.TemporaryDirectory(prefix="lemonaid-sshsig-") as scratch:
        signers, armored = Path(scratch) / "allowed_signers", Path(scratch) / "message.sig"
        signers.write_text("\n".join(allowed) + "\n")
        wrapped = [signature[i : i + 70] for i in range(0, len(signature), 70)]
        armored.write_text("\n".join([_ARMOR[0], *wrapped, _ARMOR[1]]) + "\n")
        try:
            done = _ssh_keygen(
                ["verify", "-f", str(signers), "-I", signer, "-s", str(armored)], data
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            _log.warning("ssh-keygen couldn't check a signature by %s: %s", signer, error)
            return False

    return done.returncode == 0
