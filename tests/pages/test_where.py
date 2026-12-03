"""Opening a page from a terminal: through a stand that answers, or the file itself."""

import ssl
import urllib.error
import urllib.request

import lemonaid.stand.pairing.cli
import lemonaid.stand.pairing.store
from lemonaid.pages import state, store, where


def test_without_a_stand_a_page_opens_from_its_file(tmp_path, monkeypatch):
    source = tmp_path / "page.html"
    source.write_text("<p/>")
    page, _ = store.add("brief-a", "plot", source)
    monkeypatch.setattr(where, "stand", lambda: "")

    assert where.link(page) == (page.path / "index.html").as_uri()


def test_a_stand_that_answers_serves_the_page_alone(tmp_path, monkeypatch):
    source = tmp_path / "page.html"
    source.write_text("<p/>")
    page, _ = store.add("brief-a", "plot", source)
    monkeypatch.setattr(where, "stand", lambda: "http://grove-host.local:8770")
    monkeypatch.setattr(where, "_answers", lambda url: True)

    token = state.token("brief-a", "plot")
    assert where.link(page) == f"http://grove-host.local:8770/p/{token}/"


def test_a_stand_with_a_private_certificate_answers(monkeypatch):
    def refused(url, timeout):
        raise urllib.error.URLError(ssl.SSLCertVerificationError("self-signed certificate"))

    monkeypatch.setattr(urllib.request, "urlopen", refused)
    assert where._answers("https://grove.local:8770")

    def nobody(url, timeout):
        raise urllib.error.URLError(ConnectionRefusedError())

    monkeypatch.setattr(urllib.request, "urlopen", nobody)
    assert not where._answers("https://grove.local:8770")


def test_a_stand_on_loopback_comes_first_while_it_answers(monkeypatch):
    with lemonaid.stand.pairing.store.changing(lemonaid.stand.pairing.cli.SERVED_FILE) as served:
        served.update(url="https://grove-host.local:8770", lan=True, local="http://127.0.0.1:8771")
    up = {"https://grove-host.local:8770", "http://127.0.0.1:8771"}
    monkeypatch.setattr(where, "_answers", lambda url: url in up)

    assert where.stand() == "http://127.0.0.1:8771"
    up.remove("http://127.0.0.1:8771")
    where._asked.clear()
    assert where.stand() == "https://grove-host.local:8770"
