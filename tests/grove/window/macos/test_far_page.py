"""Which servers' certificates the window for other groves' pages accepts."""

import ssl
from types import SimpleNamespace

import pytest

pytest.importorskip("webview")
pytest.importorskip("PyObjCTools")  # pywebview installs on Linux too; the window needs macOS

import Foundation  # noqa: E402
import Security  # noqa: E402

from lemonaid.grove.window.macos import far_page, far_trust  # noqa: E402
from lemonaid.remote_groves.connections import Connection  # noqa: E402
from tests.remote_groves.test_trust import _made  # noqa: E402

_SERVER = Foundation.NSURLAuthenticationMethodServerTrust


def _challenge(folder, host="127.0.0.1", port=8770, method=_SERVER):
    der = ssl.PEM_cert_to_DER_cert((folder / "grove.crt").read_text())
    _, trust = Security.SecTrustCreateWithCertificates(
        [Security.SecCertificateCreateWithData(None, der)],
        Security.SecPolicyCreateSSL(True, host),
        None,
    )
    space = SimpleNamespace(
        host=lambda: host,
        port=lambda: port,
        authenticationMethod=lambda: method,
        serverTrust=lambda: trust,
    )
    return SimpleNamespace(protectionSpace=lambda: space)


def _orchard(ca: str, url="https://127.0.0.1:8770") -> Connection:
    return Connection("a", url, "Orchard", "", ca)


def test_a_connected_groves_certificate_is_accepted_by_its_own_authority_alone(tmp_path):
    ours, other = tmp_path / "ours", tmp_path / "other"
    ca, other_ca = ((_made(folder), (folder / "ca.crt").read_text())[1] for folder in (ours, other))
    at_ours = _orchard(ca)

    for accepted in (at_ours, _orchard(f"# Orchard's authority\n{other_ca}\n{ca}")):
        disposition, credential = far_trust.judge(_challenge(ours), accepted)
        assert disposition == Foundation.NSURLSessionAuthChallengeUseCredential and credential
    unreadable = "-----BEGIN CERTIFICATE-----\nA\n-----END CERTIFICATE-----"
    for ca_text in (other_ca, unreadable, "no certificate"):
        assert far_trust.judge(_challenge(ours), _orchard(ca_text)) == far_trust.REFUSED
    misnamed = _orchard(ca, "https://localhost:8770")
    assert far_trust.judge(_challenge(ours, host="localhost"), misnamed) == far_trust.REFUSED
    for usual, connection in (
        (_challenge(ours), _orchard("")),
        (_challenge(ours, port=8771), at_ours),
        (_challenge(ours, host="example.org"), at_ours),
        (_challenge(ours, method=Foundation.NSURLAuthenticationMethodHTTPBasic), at_ours),
    ):
        assert far_trust.judge(usual, connection) == far_trust.USUAL


def test_the_delegate_answers_webkit_with_the_judgement(tmp_path):
    _made(tmp_path / "ours"), _made(tmp_path / "other")
    delegate, answers = far_page._Delegate.alloc().init(), []
    for folder in ("ours", "other"):
        delegate.connection = _orchard((tmp_path / folder / "ca.crt").read_text())
        delegate.webView_didReceiveAuthenticationChallenge_completionHandler_(
            None, _challenge(tmp_path / "ours"), lambda *answer: answers.append(answer[0])
        )

    assert answers == [
        Foundation.NSURLSessionAuthChallengeUseCredential,
        Foundation.NSURLSessionAuthChallengeCancelAuthenticationChallenge,
    ]
