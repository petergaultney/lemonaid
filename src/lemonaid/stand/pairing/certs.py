"""The HTTPS certificates `stand serve --lan` makes for each home network when it isn't given one.

Each network gets a CA of its own, made by `stand pair`, which signs the grove's certificate and is
then dropped: its key is never written to disk, so nothing on the laptop can sign another
certificate. A phone trusts each network's CA once. The grove's certificate names every address in
the /24 that holds the laptop's address (or the whole network, if smaller), except the router's, so
a new DHCP lease on that network needs only a new pairing, not a new CA."""

import contextlib
import dataclasses
import datetime
import fcntl
import hashlib
import ipaddress
import os
import shutil
import tempfile
from collections import abc
from pathlib import Path

try:  # the `pair` extra
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
except ImportError:
    x509 = None  # type: ignore[assignment]

MISSING = (
    "The stand's own certificates need the `pair` extra: uv tool install 'lemonaid-inbox[pair]'"
)
FOLDER = "tls"  # beside the other pairing files, one folder per home router
CA, CERT, KEY = "ca.crt", "grove.crt", "grove.key"
_CURRENT = "current"  # a link to the generation in use, replaced in one step
_GENERATION = "gen-"
VALID_DAYS = 825  # the longest Apple accepts for a TLS server certificate
_COVERED_PREFIX = 24


@dataclasses.dataclass(frozen=True)
class Network:
    name: str  # the laptop's `.local` name
    address: str
    network: ipaddress.IPv4Network
    gateway: str  # left out of the certificate, so its key can't speak for the router


def folder(root: Path, router: str) -> Path:
    return root / router.replace(":", "-")


def covered(address: str, network: ipaddress.IPv4Network) -> ipaddress.IPv4Network:
    if network.prefixlen >= _COVERED_PREFIX:
        return network

    return ipaddress.IPv4Network(f"{address}/{_COVERED_PREFIX}", strict=False)


def _names(here: Network) -> "list[x509.GeneralName]":
    block = covered(here.address, here.network)
    hosts = (a for a in block.hosts() if str(a) != here.gateway)
    return [x509.DNSName(here.name), *(x509.IPAddress(a) for a in hosts)]


def _ca(
    here: Network, now: datetime.datetime, key: "ec.EllipticCurvePrivateKey"
) -> "x509.Certificate":
    block = covered(here.address, here.network)
    name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, f"lemonaid {here.name} {block} {now:%Y-%m-%d}")]
    )
    constraints = x509.NameConstraints(
        permitted_subtrees=[x509.DNSName(here.name), x509.IPAddress(block)], excluded_subtrees=None
    )
    usage = x509.KeyUsage(False, False, False, False, False, True, True, False, False)
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(hours=1))
        .not_valid_after(now - datetime.timedelta(hours=1) + datetime.timedelta(days=VALID_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(usage, critical=True)
        .add_extension(constraints, critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )


def _grove(
    here: Network,
    now: datetime.datetime,
    ca: "x509.Certificate",
    ca_key: "ec.EllipticCurvePrivateKey",
    key: "ec.EllipticCurvePrivateKey",
) -> "x509.Certificate":
    usage = x509.KeyUsage(True, False, False, False, False, False, False, False, False)
    return (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, here.name)]))
        .issuer_name(ca.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(hours=1))
        .not_valid_after(now - datetime.timedelta(hours=1) + datetime.timedelta(days=VALID_DAYS))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(usage, critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectAlternativeName(_names(here)), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )


def _write(path: Path, content: bytes, mode: int) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as out:
        out.write(content)


def generation(where: Path) -> Path | None:
    """The folder holding the CA, certificate and key in use for a network, which never changes
    once in use: a reader takes all three from it, so they always belong together."""
    try:
        return where / os.readlink(where / _CURRENT)
    except OSError:
        return None


def covers(generation: Path, name: str, address: str, now: datetime.datetime) -> bool:
    try:
        cert = x509.load_pem_x509_certificate((generation / CERT).read_bytes())
        named = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except (OSError, ValueError, x509.ExtensionNotFound):
        return False

    in_date = cert.not_valid_before_utc <= now < cert.not_valid_after_utc
    return (
        in_date
        and name in named.get_values_for_type(x509.DNSName)
        and ipaddress.IPv4Address(address) in named.get_values_for_type(x509.IPAddress)
    )


@contextlib.contextmanager
def _publishing(where: Path) -> abc.Iterator[None]:
    """One issuer at a time per network, so none removes the generation another just published."""
    with open(where / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def issue(where: Path, here: Network, now: datetime.datetime) -> bool:
    """Makes a CA for *here*'s network, and with it the grove's certificate and key, as a new
    generation in *where* that replaces the one in use only once all three are written. Makes
    none if the one in use already covers *here*."""
    ca_key, key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    ca = _ca(here, now, ca_key)
    where.mkdir(mode=0o700, parents=True, exist_ok=True)
    with _publishing(where):
        in_use = generation(where)
        if in_use is not None and covers(in_use, here.name, here.address, now):
            return False  # another issuer got here first, and a phone may already have its CA

        _published(where, here, now, ca, ca_key, key)
        return True


def _published(
    where: Path,
    here: Network,
    now: datetime.datetime,
    ca: "x509.Certificate",
    ca_key: "ec.EllipticCurvePrivateKey",
    key: "ec.EllipticCurvePrivateKey",
) -> None:
    staged = Path(tempfile.mkdtemp(prefix=_GENERATION, dir=where))
    pem = serialization.Encoding.PEM
    private = key.private_bytes(
        pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    _write(staged / KEY, private, 0o600)
    _write(staged / CERT, _grove(here, now, ca, ca_key, key).public_bytes(pem), 0o644)
    _write(staged / CA, ca.public_bytes(pem), 0o644)
    link = where / f".{staged.name}"
    os.symlink(staged.name, link)
    link.replace(where / _CURRENT)
    for old in where.glob(f"{_GENERATION}*"):
        if old != staged:
            shutil.rmtree(old, ignore_errors=True)  # a reader that loses one looks again


def current_ca(where: Path) -> bytes | None:
    """The CA in use for a network, read again if a new generation replaced it mid-read."""
    for _ in range(2):
        found = generation(where)
        if found is None:
            return None

        try:
            return (found / CA).read_bytes()
        except FileNotFoundError:
            continue
    return None


def der(ca_pem: bytes) -> bytes:
    return x509.load_pem_x509_certificate(ca_pem).public_bytes(serialization.Encoding.DER)


def fingerprint(ca_der: bytes) -> str:
    """The certificate's SHA-256 fingerprint as phones show it: pairs of hex digits and colons."""
    return ":".join(f"{b:02X}" for b in hashlib.sha256(ca_der).digest())


def forget(root: Path, routers: abc.Collection[str]) -> None:
    """Removes the certificates of every network but *routers*'."""
    kept = {folder(root, r).name for r in routers}
    for found in root.iterdir() if root.is_dir() else ():
        if found.is_dir() and found.name not in kept:
            shutil.rmtree(found)
