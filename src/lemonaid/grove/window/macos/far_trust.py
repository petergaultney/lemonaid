"""Which servers the window for a connected grove's pages accepts: that grove's own, by the authority
the connection trusts, and any other by WebKit's usual checks."""

import re
import ssl
from typing import Any

import Foundation
import Security

from ....log import get_logger
from ....remote_groves.connections import Connection
from .. import far_address

_log = get_logger("grove.window")
_CERTIFICATE = re.compile(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", re.DOTALL)

USUAL = (Foundation.NSURLSessionAuthChallengePerformDefaultHandling, None)
REFUSED = (Foundation.NSURLSessionAuthChallengeCancelAuthenticationChallenge, None)


def _authorities(ca: str) -> list[Any]:
    """The certificates in *ca*, which may hold comments too, as Python's own reading allows."""
    made = (
        Security.SecCertificateCreateWithData(None, ssl.PEM_cert_to_DER_cert(pem))
        for pem in _CERTIFICATE.findall(ca)
    )
    return [certificate for certificate in made if certificate is not None]


def _trusted(trust: Any, ca: str) -> bool:
    """Whether *trust* checks out by the authorities *ca* alone, name and dates included."""
    try:
        authorities = _authorities(ca)
    except ValueError as error:
        _log.warning("a connected grove's authority can't be read: %s", error)
        return False

    Security.SecTrustSetAnchorCertificates(trust, authorities)
    Security.SecTrustSetAnchorCertificatesOnly(trust, True)
    good, error = Security.SecTrustEvaluateWithError(trust, None)
    if not good:
        _log.warning("a connected grove's certificate was refused: %s", error)
    return bool(good)


def judge(challenge: Any, connection: Connection) -> tuple[int, Any | None]:
    """What to answer WebKit's *challenge* with: a disposition and a credential."""
    space = challenge.protectionSpace()
    asked = ("https", space.host().strip("[]").lower(), space.port())
    if (
        not connection.ca
        or space.authenticationMethod() != Foundation.NSURLAuthenticationMethodServerTrust
        or asked != far_address.address(connection.url)
    ):
        return USUAL

    trust = space.serverTrust()
    if not _trusted(trust, connection.ca):
        return REFUSED

    credential = Foundation.NSURLCredential.credentialForTrust_(trust)
    return Foundation.NSURLSessionAuthChallengeUseCredential, credential
