"""Making this network's CA when `stand pair` needs one, and handing it to a phone. The phone
doesn't trust the grove's HTTPS until it has the CA, so the CA goes over plain HTTP, once, from a
server that answers only this network for a few minutes, at a path the QR code carries and no one
else can guess.

Plain HTTP can't prove where the file came from: someone on the network who intercepts the
laptop's traffic at that moment could hand the phone their own CA instead. The laptop shows the
CA's fingerprint, and the phone shows the fingerprint of the CA it installed, so the user can
compare the two. Android shows it only once the CA is installed, so the phone stays offline from
before the install until the two match."""

import datetime
import http.server
import ipaddress
import secrets
import sys
import threading
import time
from collections import abc
from pathlib import Path

try:
    import segno
except ImportError:  # the `pair` extra
    segno = None  # type: ignore[assignment]

from ...log import get_logger
from . import certs, lan

_log = get_logger("stand")

OFFER_SECONDS = 5 * 60
_PAIRS_PER_LINE = 8


def _handler(
    path: str,
    ca_der: bytes,
    network: ipaddress.IPv4Network,
    claimed: abc.Callable[[], bool],
    served: abc.Callable[[str], None],
) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            peer = ipaddress.ip_address(self.client_address[0])
            if peer not in network or self.path != path or not claimed():
                self.send_error(404)
                return

            self.send_response(200)
            self.send_header("Content-Type", "application/x-x509-ca-cert")
            filename = path.rsplit("/", 1)[1]
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(ca_der)))
            self.end_headers()
            self.wfile.write(ca_der)
            served(str(peer))

        def log_message(self, format: str, *args: object) -> None:  # leaves out the secret path
            _log.info("CA offer: %s from %s", self.command, self.client_address[0])

    return Handler


def _closed(server: http.server.ThreadingHTTPServer) -> None:
    server.shutdown()
    server.server_close()


def _offered(
    address: str, port: int, path: str, ca_der: bytes, network: ipaddress.IPv4Network
) -> tuple[http.server.ThreadingHTTPServer, threading.Event]:
    claimed_once, taken, claiming = threading.Event(), threading.Event(), threading.Lock()
    deadline = time.monotonic() + OFFER_SECONDS

    def claimed() -> bool:
        """Whether this request is the first and in time, which alone gets the CA."""
        with claiming:
            if claimed_once.is_set() or time.monotonic() >= deadline:
                return False

            claimed_once.set()
            return True

    def served(peer: str) -> None:
        print(f"\n{peer} downloaded the CA.", flush=True)
        taken.set()

    server = http.server.ThreadingHTTPServer(
        (address, port), _handler(path, ca_der, network, claimed, served)
    )
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    expiry = threading.Timer(OFFER_SECONDS, _closed, (server,))
    expiry.daemon = True
    expiry.start()
    return server, taken


def lines(fingerprint: str) -> str:
    pairs = fingerprint.split(":")
    return "\n".join(
        "    " + ":".join(pairs[i : i + _PAIRS_PER_LINE])
        for i in range(0, len(pairs), _PAIRS_PER_LINE)
    )


def _steps(link: str, fingerprint: str) -> str:
    return "\n".join(
        [
            "",
            "On the phone (Android; docs/stand.md has the iPhone's steps):",
            "",
            f"1. Scan it, or open {link}",
            f"   It works once, within {OFFER_SECONDS // 60} minutes. If Chrome says the file can't be"
            " downloaded securely, keep it.",
            "2. Go offline: turn on airplane mode, and check that Wi-Fi is off too. Until step 4, the",
            "   phone can't tell this CA from an attacker's, and offline neither can do anything.",
            '3. Install it: search Settings for "CA certificate", and choose the downloaded file.',
            '4. Check it: search Settings for "trusted credentials", open the User tab, tap the entry',
            '   that starts with "lemonaid", and scroll to its SHA-256 fingerprint. Compare every',
            "   pair with:",
            "",
            lines(fingerprint),
            "",
            "5. Only if they all match, go back online.",
        ]
    )


def hand_over(
    address: str,
    port: int,
    network: ipaddress.IPv4Network,
    ca_der: bytes,
    filename: str,
    fingerprint: str,
    interactive: bool,
) -> None:
    """Serves the CA at a one-time link and shows it, until the user says the phone has installed
    it, or, when not *interactive*, until it is downloaded or the offer runs out."""
    path = f"/{secrets.token_urlsafe(16)}/{filename}"
    try:
        server, taken = _offered(address, port, path, ca_der, network)
    except OSError as error:
        sys.exit(f"Can't offer the CA at {address}:{port}: {error}")

    link = f"http://{address}:{port}{path}"
    if segno is not None:
        segno.make(link, error="m").terminal(compact=True)
        print("\nThe code above downloads this network's CA.")
    print(
        f"{_steps(link, fingerprint)}\n\n"
        "Anything different, or no such entry? Don't go back online: remove it there, since"
        " someone else's CA may have reached the phone.",
        flush=True,
    )
    try:
        if interactive:
            input(
                "\nPress Enter once every pair matches and the phone is online, for the pairing code. "
            )
        else:
            taken.wait(OFFER_SECONDS)
    finally:
        _closed(server)
    if not taken.is_set():
        print(
            "This laptop never served the CA. If the phone has one, it came from somewhere else:"
            " remove it."
        )


def trusted(
    root: Path, spot: lan.Spot, name: str, port: int, again: bool, interactive: bool
) -> None:
    """Makes a CA and certificate for *spot*'s network unless it has one that covers the laptop's
    address, and offers the CA to a phone when it is new or *again* asks for it."""
    if certs.x509 is None:
        sys.exit(certs.MISSING)

    where = certs.folder(root, spot.router)
    now = datetime.datetime.now(datetime.UTC)
    generation = certs.generation(where)
    here = certs.Network(name, spot.address, spot.network, spot.gateway)
    made = (
        generation is None or not certs.covers(generation, name, spot.address, now)
    ) and certs.issue(where, here, now)
    if made:
        block = certs.covered(spot.address, spot.network)
        print(
            f"Made a CA for {block} and {name}, signed the grove's certificate with it, and"
            " deleted its key. Each device trusts it once."
        )
    if not (made or again):
        return

    ca_pem = certs.current_ca(where)
    if ca_pem is None:
        sys.exit(f"Can't read the CA in {where}")

    ca_der = certs.der(ca_pem)
    block = certs.covered(spot.address, spot.network)
    filename = f"lemonaid-{block.network_address}-{block.prefixlen}.crt"
    hand_over(
        spot.address, port, spot.network, ca_der, filename, certs.fingerprint(ca_der), interactive
    )
