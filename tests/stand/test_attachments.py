"""Files a browser attaches to a message: how they are kept, found again, and handed on."""

import base64
import os
import time

from lemonaid.stand import attachment_serving, attachments


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def test_a_saved_file_is_found_by_its_id_under_a_safe_name():
    saved = attachments.save("../../etc/pass wd?.txt", "text/plain", _b64(b"hello"))

    assert isinstance(saved, dict)
    assert (saved["name"], saved["size"], saved["mime"]) == ("pass wd_.txt", 5, "text/plain")
    [found] = attachments.found([saved["id"]])
    assert found.path.read_bytes() == b"hello"
    assert found.path.parent.parent == attachments._root()
    assert found.mime == "text/plain"


def test_names_lose_what_could_hide_or_escape_them():
    assert attachments.safe_name("C:\\Users\\ada\\photo.JPG") == "photo.JPG"
    assert attachments.safe_name(".hidden") == "hidden"
    assert attachments.safe_name("...") == "file"
    long = attachments.safe_name("a" * 300 + ".pdf")
    assert len(long) == 100 and long.endswith(".pdf")


def test_what_cant_be_kept_is_refused_in_words(monkeypatch):
    monkeypatch.setattr(attachments, "MAX_BYTES", 4)

    assert attachments.save("big.bin", "", _b64(b"12345")) == "big.bin is larger than 0 MB"
    assert attachments.save("none.txt", "", "") == "none.txt is empty"
    assert attachments.save("bad.txt", "", "not base64!") == "the file didn't arrive whole"


def test_an_id_that_names_nothing_kept_is_refused():
    assert attachments.found(["../../secrets"]) == (
        "an attachment is gone from the server; remove it and attach it again"
    )
    assert attachments.found(["20261126-120000-0123abcd"]) == (
        "an attachment is gone from the server; remove it and attach it again"
    )
    many = [attachments.save(f"{n}.txt", "", _b64(b"x"))["id"] for n in range(11)]
    assert attachments.found(many) == "a message takes at most 10 files"


def test_a_dropped_file_is_gone():
    saved = attachments.save("a.txt", "", _b64(b"x"))

    assert attachments.drop(saved["id"]) == ""
    assert isinstance(attachments.found([saved["id"]]), str)


def test_old_files_go_at_the_next_upload():
    old = attachments.save("old.txt", "", _b64(b"x"))
    folder = attachments._root() / old["id"]
    long_ago = time.time() - (attachments.KEEP_DAYS + 1) * 86400
    os.utime(folder, (long_ago, long_ago))

    attachments.save("new.txt", "", _b64(b"y"))

    assert not folder.exists()


def test_a_terminal_lemon_gets_the_paths_after_the_text():
    one = attachments.found([attachments.save("a.png", "image/png", _b64(b"x"))["id"]])
    assert isinstance(one, list)

    assert attachments.as_text("look", one) == f"look\n\nAttached file:\n- {one[0].path}"
    assert attachments.as_text("", one) == f"Attached file:\n- {one[0].path}"
    assert attachments.as_text("just words", []) == "just words"


def _saved(name: str, raw: bytes = b"hello", mime: str = "") -> dict:
    saved = attachments.save(name, mime, _b64(raw))
    assert isinstance(saved, dict)
    return saved


def test_a_send_names_its_files_in_order_and_keeps_their_age():
    first, second = _saved("a.txt"), _saved("a.txt")
    key = "d59ed73a-43ee-4d91-b596-63b8cd02e626"
    for position, each in enumerate(attachments.found([second["id"], first["id"]])):
        os.utime(each.path.parent, (1000, 1000))
        each.sent(key, position)
        assert each.path.parent.stat().st_mtime == 1000

    assert [each.id for _, each in sorted(attachments.sent_with(key).items())] == [
        second["id"],
        first["id"],
    ]
    assert attachments.sent_with("*") == {}


def test_lent_files_go_a_week_after_the_last_send_and_others_stay():
    lent, other = _saved("a.jpg"), _saved("b.jpg")
    folders = [attachments._root() / each["id"] for each in (lent, other)]
    [file] = attachments.found([lent["id"]])
    past = time.time() - (attachments.LENT_DAYS + 1) * 86400
    file.lent()
    for each in (*folders, folders[0] / attachments._LENT):
        os.utime(each, (past, past))

    file.lent()  # sent again
    _saved("new.txt")
    assert [each.exists() for each in folders] == [True, True]

    os.utime(folders[0] / attachments._LENT, (past, past))
    _saved("newer.txt")
    assert [each.exists() for each in folders] == [False, True]


def test_a_file_the_lemon_already_deleted_can_still_be_noted_as_lent():
    saved = _saved("a.jpg")
    [file] = attachments.found([saved["id"]])
    attachments.drop(saved["id"])

    file.lent()

    assert not (attachments._root() / saved["id"]).exists()


def test_no_files_leave_the_text_as_it_is():
    assert attachments.in_folder("just words", []) == "just words"


def test_only_a_kept_file_is_served_and_only_under_its_own_name(tmp_path):
    saved = _saved("a photo.png", b"png", "image/png")

    answer = attachment_serving.get(f"attachments/{saved['id']}/a%20photo.png")

    assert answer.content == b"png"
    assert answer.headers["Content-Type"] == "image/png"
    assert answer.headers["Content-Disposition"].startswith("inline")
    for asked in (
        f"attachments/{saved['id']}/.mime",
        f"attachments/{saved['id']}/other.png",
        f"attachments/{saved['id']}/..%2F{saved['id']}%2Fa%20photo.png",
        "attachments/../a%20photo.png",
        "attachments/20200101-000000-00000000/a%20photo.png",
    ):
        assert attachment_serving.get(asked) is None, asked


def test_a_link_out_of_the_attachments_is_not_served(tmp_path):
    saved = _saved("a.txt")
    path = attachments.kept(saved["id"]).path
    (tmp_path / "secret").write_text("secret")
    path.unlink()
    path.symlink_to(tmp_path / "secret")

    assert attachment_serving.get(f"attachments/{saved['id']}/a.txt") is None


def test_a_file_that_could_run_in_the_browser_is_a_download_whatever_it_claims():
    saved = _saved("page.html", b"<script></script>", "image/png")

    headers = attachment_serving.get(f"attachments/{saved['id']}/page.html").headers

    assert headers["Content-Type"] == "application/octet-stream"
    assert headers["Content-Disposition"].startswith("attachment")
    assert "sandbox" in headers["Content-Security-Policy"]


def test_a_pdf_downloads_since_its_viewer_wont_run_sandboxed():
    saved = _saved("notes.pdf", b"%PDF-1.4", "application/pdf")

    headers = attachment_serving.get(f"attachments/{saved['id']}/notes.pdf").headers

    assert headers["Content-Disposition"].startswith("attachment")
    assert "sandbox" in headers["Content-Security-Policy"]
