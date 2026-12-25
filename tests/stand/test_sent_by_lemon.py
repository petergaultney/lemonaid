"""The files a lemon sent its user are served only as its conversation records them."""

from lemonaid.conversation import entry
from lemonaid.stand import attachment_serving, sent_attachments, sent_by_lemon


def _sent(path):
    return entry.Entry(entry.LEMON, "here", "", given=(str(path),), call="toolu_1")


def test_a_sent_file_links_by_its_call_and_place_and_is_found_again(tmp_path):
    shot = tmp_path / "a shot.png"
    shot.write_bytes(b"png")
    shown, _ = sent_attachments.of("claude:ab", [_sent(shot)])

    (_, size, _, link) = shown[0]["files"][0]
    asked = sent_by_lemon.asked(link)

    assert size == 3
    assert asked == ("claude:ab", "toolu_1", 0, "a shot.png")
    assert sent_by_lemon.found([_sent(shot)], *asked[1:]) == shot


def test_only_the_named_file_of_a_recorded_call_is_found(tmp_path):
    shot = tmp_path / "a.png"
    shot.write_bytes(b"png")
    entries = [_sent(shot), entry.Entry(entry.LEMON, "x", "")]

    assert sent_by_lemon.found(entries, "toolu_1", 1, "a.png") is None
    assert sent_by_lemon.found(entries, "toolu_1", 0, "b.png") is None
    assert sent_by_lemon.found(entries, "toolu_2", 0, "a.png") is None
    assert sent_by_lemon.found(entries, "", 0, "a.png") is None


def test_a_file_since_removed_shows_as_gone_without_a_link(tmp_path):
    shown, _ = sent_attachments.of("claude:ab", [_sent(tmp_path / "gone.png")])

    assert shown[0]["files"] == [("gone.png", -1, "", "")]


def test_a_request_path_that_is_not_a_lemon_file_is_not_asked_for():
    assert sent_by_lemon.asked("lemon-files/claude%3Aab/toolu_1/x/a.png") is None
    assert sent_by_lemon.asked("lemon-files/claude%3Aab/toolu_1") is None


def test_a_file_over_the_serving_limit_has_no_link(tmp_path, monkeypatch):
    big = tmp_path / "big.bin"
    big.write_bytes(b"12345")
    monkeypatch.setattr(sent_by_lemon, "MAX_BYTES", 4)

    shown, _ = sent_attachments.of("claude:ab", [_sent(big)])

    assert shown[0]["files"] == [("big.bin", -2, "", "")]
    assert attachment_serving.of_file(big, 4) is None


def test_a_name_that_is_not_ascii_or_holds_quotes_stays_in_one_header(tmp_path):
    odd = tmp_path / 'ab"\u6771\u4eac.png'
    odd.write_bytes(b"png")

    disposition = attachment_serving.of_file(odd).headers["Content-Disposition"]

    assert disposition.isascii()
    assert disposition == (
        "inline; filename=\"ab___.png\"; filename*=UTF-8''ab%22%E6%9D%B1%E4%BA%AC.png"
    )
