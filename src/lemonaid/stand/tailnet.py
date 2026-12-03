"""What Tailscale says about this machine: the address `stand serve` listens on by default, and the
names a browser on the tailnet may call it by."""

import json
import subprocess

from ..log import get_logger

_log = get_logger("stand")
_LOOPBACK = frozenset({"127.0.0.1", "::1"})


def _tailscale(*args: str) -> str:
    """What `tailscale` prints, or "" when it can't say."""
    try:
        cp = subprocess.run(
            ["tailscale", *args], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        _log.info("tailscale %s: %s", " ".join(args), error)
        return ""

    return cp.stdout if cp.returncode == 0 else ""


def address() -> str:
    """This machine's Tailscale IPv4 address, or ""."""
    found = _tailscale("ip", "-4").split()
    return found[0] if found else ""


def _dns_name(status: str) -> str:
    """This machine's MagicDNS name, such as `grove-host.example.ts.net`, from `status --json`."""
    try:
        return str(json.loads(status).get("Self", {}).get("DNSName", "")).rstrip(".").lower()
    except (ValueError, AttributeError):
        return ""


def names(host: str, also: frozenset[str]) -> frozenset[str]:
    """The names a browser may give in `Host` for a server listening on *host*: that address, this
    machine's MagicDNS name and its short form, which `tailscale serve` passes on, `localhost` on
    loopback, and *also*."""
    full = _dns_name(_tailscale("status", "--json"))
    return frozenset(
        {
            host.lower(),
            *({full, full.split(".")[0]} if full else ()),
            *({"localhost", *_LOOPBACK} if host in _LOOPBACK else ()),
            *(name.lower() for name in also),
        }
    )
