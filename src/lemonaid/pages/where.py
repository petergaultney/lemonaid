"""Where to open a page from a terminal: through a stand that answers here, so the page can
save, or else the file itself, which can't."""

import ssl
import threading
import time
import urllib.error
import urllib.request

import lemonaid.stand.pairing.cli
import lemonaid.stand.pairing.store

from . import state, store

_ASKED_SECONDS = 60.0
_asked: dict[str, tuple[float, bool]] = {}  # by stand URL: when it was asked, and if it answered
_lock = threading.Lock()


def _served() -> list[str]:
    """Where `stand serve` last said it serves, on this machine's loopback first: a link there
    needs no certificate."""
    found = lemonaid.stand.pairing.store.read(lemonaid.stand.pairing.cli.SERVED_FILE)
    return [str(u).rstrip("/") for u in (found.get("local"), found.get("url")) if u]


def _answers(url: str) -> bool:
    """Whether a server answers at *url*, whatever it says: a paired stand refuses this caller."""
    try:
        urllib.request.urlopen(f"{url}/icon.svg", timeout=1).close()
    except urllib.error.HTTPError:
        return True
    except urllib.error.URLError as error:
        return isinstance(error.reason, ssl.SSLError)  # a certificate from a private CA: it's there
    except OSError:
        return False
    return True


def _answering(url: str) -> bool:
    """`_answers`, asked at most once a minute: a brief view draws pages every few seconds."""
    now = time.monotonic()
    with _lock:
        kept = _asked.get(url)
    if kept and now - kept[0] < _ASKED_SECONDS:
        return kept[1]

    found = _answers(url)
    with _lock:
        _asked[url] = (now, found)
    return found


def alone(url: str, page: store.Page) -> str:
    """The page by itself at the stand at *url*, sandboxed as in a lemon's page."""
    return f"{url}/p/{state.token(page.owner, page.name)}/"


def stand() -> str:
    return next((url for url in _served() if _answering(url)), "")


def link(page: store.Page) -> str:
    url = stand()
    return alone(url, page) if url else (page.path / store.INDEX).as_uri()
