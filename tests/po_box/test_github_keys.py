import datetime
import os

from lemonaid.po_box import github_keys

_DAY = datetime.timedelta(days=1)
_KEY = "ssh-ed25519 AAAAC3Nza"


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _fails(login: str) -> str:
    raise OSError("offline")


def test_a_fresh_copy_is_used_without_fetching(tmp_path):
    (tmp_path / "ada.keys").write_text(f"{_KEY}\n")

    assert github_keys.keys("ada", _DAY, tmp_path, _fails, _now()) == [_KEY]


def test_a_stale_copy_is_refetched(tmp_path):
    cached = tmp_path / "ada.keys"
    cached.write_text("ssh-ed25519 AAAAold\n")
    two_days_ago = _now().timestamp() - 2 * 86400
    os.utime(cached, (two_days_ago, two_days_ago))

    found = github_keys.keys("ada", _DAY, tmp_path, lambda login: f"{_KEY}\n", _now())

    assert found == [_KEY] and cached.read_text() == f"{_KEY}\n"


def test_when_github_cant_be_reached_a_stale_copy_is_used_and_none_means_none(tmp_path):
    cached = tmp_path / "ada.keys"
    cached.write_text(f"{_KEY}\n")
    two_days_ago = _now().timestamp() - 2 * 86400
    os.utime(cached, (two_days_ago, two_days_ago))

    assert github_keys.keys("ada", _DAY, tmp_path, _fails, _now()) == [_KEY]
    assert github_keys.keys("bob", _DAY, tmp_path, _fails, _now()) is None
