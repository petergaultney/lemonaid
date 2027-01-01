"""One-time pairing codes: either form pairs once, before it expires, and too many wrong
guesses cancel it."""

import json

from lemonaid.stand.pairing import codes, store


def test_the_long_code_pairs_once():
    issued = codes.issue(1000.0, "phone")

    assert codes.redeem(issued.long, 1001.0).label == "phone"
    assert codes.redeem(issued.long, 1002.0) is None


def test_the_typed_code_pairs_however_it_is_typed():
    issued = codes.issue(1000.0)
    typed = issued.typed.lower().replace("-", " ")

    assert len(issued.typed) == 9 and issued.typed[4] == "-"
    assert codes.redeem(typed, 1001.0).label == ""


def test_either_code_spends_the_other():
    issued = codes.issue(1000.0)
    codes.redeem(issued.typed, 1001.0)

    assert codes.redeem(issued.long, 1002.0) is None


def test_a_code_expires():
    issued = codes.issue(1000.0)

    assert codes.redeem(issued.typed, 1000.0 + codes.EXPIRES_SECONDS) is None


def test_a_new_code_cancels_the_last():
    first = codes.issue(1000.0)
    codes.issue(1001.0)

    assert codes.redeem(first.typed, 1002.0) is None


def test_too_many_wrong_codes_cancel_the_pending_one():
    issued = codes.issue(1000.0)
    for _ in range(codes.WRONG_LIMIT - 1):
        assert codes.redeem("BBBB-BBBB", 1001.0) is None

    assert codes.redeem(issued.typed, 1001.0).label == ""

    issued = codes.issue(1002.0)
    for _ in range(codes.WRONG_LIMIT):
        codes.redeem("BBBB-BBBB", 1003.0)
    assert codes.redeem(issued.typed, 1003.0) is None


def test_only_hashes_are_kept_and_only_the_owner_reads_them():
    issued = codes.issue(1000.0)
    path = store.folder() / "pending.json"

    assert issued.long not in path.read_text() and issued.typed[:4] not in path.read_text()
    assert json.loads(path.read_text())["hashes"]
    assert path.stat().st_mode & 0o077 == 0


def test_a_long_code_with_dashes_still_pairs(monkeypatch):
    monkeypatch.setattr(codes.secrets, "token_urlsafe", lambda n: "ab-cd_ef-gh-ij-kl-mn-op")
    issued = codes.issue(1000.0)

    assert codes.redeem(issued.long, 1001.0).label == ""


def test_a_code_carries_how_long_its_device_stays_paired():
    issued = codes.issue(1000.0, lasts=30 * 86400.0)

    assert codes.redeem(issued.typed, 1001.0).lasts == 30 * 86400.0


def test_a_view_only_code_is_kept_where_an_older_lemonaid_finds_it_wrong():
    issued = codes.issue(1000.0, view_only=True)

    hashes = store.read("pending.json")["hashes"]
    assert not {codes._hash(issued.long), codes._hash(issued.typed.replace("-", ""))} & set(hashes)
    assert codes.redeem(issued.typed, 1001.0).view_only
