import threading
import time

import pytest

from pith import host
from pith.comments import notice

from ..conftest import inbox_rows


def test_a_reply_posted_while_another_is_read_keeps_its_row_unread(tmp_path, monkeypatch) -> None:
    """A reply posted while a reading is still updating the row ends with the row unread,
    counting only the reply."""
    path = tmp_path / "a.py"
    path.write_text("x = 1\n")
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    showing, carry_on = threading.Event(), threading.Event()
    real_read_row = host.read_row

    def read_row_after_a_pause(channel, *args):
        if threading.current_thread().name == "seen":
            showing.set()
            carry_on.wait(5)
        real_read_row(channel, *args)

    monkeypatch.setattr(host, "read_row", read_row_after_a_pause)
    seeing = threading.Thread(target=notice.seen, args=(path, ["First"]), name="seen")
    seeing.start()
    showing.wait(5)
    replying = threading.Thread(
        target=notice.replied,
        args=(path, "A (Author)", "Second", "two"),
        kwargs={"lemon": "claude:a"},
    )
    replying.start()
    time.sleep(0.3)
    carry_on.set()

    seeing.join(10)
    replying.join(10)

    row = inbox_rows()[notice.channel(path, "claude:a")]
    assert notice.unread_ids(path) == ["Second"]
    assert (row["status"], row["name"]) == ("unread", "↳ 💬 a.py · 1 unread")


def test_each_lemon_has_its_own_row_for_a_file_and_the_file_counts_them_all(tmp_path) -> None:
    path = tmp_path / "a.md"
    path.write_text("# A\n")
    notice.replied(path, "A (Author)", "FromA", "one", lemon="claude:a")
    notice.replied(path, "B (Author)", "FromB", "two", lemon="claude:b")

    both = notice.unread_ids(path)
    notice.seen(path, ["FromA"])

    rows = inbox_rows()
    assert sorted(both) == ["FromA", "FromB"]
    assert rows[notice.channel(path, "claude:a")]["status"] == "read"
    assert rows[notice.channel(path, "claude:b")]["under"] == "claude:b"
    assert rows[notice.channel(path, "claude:b")]["status"] == "unread"
    assert notice.unread_ids(path) == ["FromB"]


def test_a_row_written_before_rows_named_their_lemon_still_counts(tmp_path) -> None:
    path = tmp_path / "a.md"
    path.write_text("# A\n")
    notice.replied(path, "A (Author)", "Older", "one")
    notice.replied(path, "A (Author)", "Newer", "two", lemon="claude:a")

    found = notice.unread_ids(path)
    notice.seen(path, ["Older", "Newer"])

    assert found == ["Older", "Newer"]
    assert notice.unread_ids(path) == []


def test_reading_a_reply_leaves_another_file_s_row_alone(tmp_path) -> None:
    """Ids are unique within a file only, and a path may contain the channel's separator."""
    first, second = tmp_path / "a.md", tmp_path / "a.md|draft.md"
    first.write_text("# A\n")
    second.write_text("# B\n")
    notice.replied(first, "A (Author)", "SameId", "one", lemon="claude:a")
    notice.replied(second, "A (Author)", "SameId", "two", lemon="claude:a")

    notice.seen(first, ["SameId"])

    assert notice.unread_ids(first) == []
    assert notice.unread_ids(second) == ["SameId"]


def test_the_row_names_the_file_counts_its_unread_replies_and_shows_the_latest(tmp_path) -> None:
    path = tmp_path / "guide.md"
    path.write_text("# G\n")
    notice.replied(path, "A (Author)", "One", "first\nmore", lemon="claude:a")
    notice.replied(path, "A (Author)", "Two", "second", lemon="claude:a")
    shown = dict(inbox_rows()[notice.channel(path, "claude:a")])
    notice.seen(path, ["One", "Two"])

    read = inbox_rows()[notice.channel(path, "claude:a")]

    assert (shown["name"], shown["message"]) == ("↳ 💬 guide.md · 2 unread", "A (Author): second")
    assert read["status"] == "read"


def _commented(comment_id: str) -> str:
    from pith.comments import edits

    text = "Review this.\n"
    added = edits.add_comment(
        text,
        "markdown",
        0,
        6,
        author="a",
        body="b",
        at="2026-11-23T10:00:00Z",
        comment_id=comment_id,
    )
    return edits.apply(text, added.edits)


def test_a_removed_comment_leaves_its_row_and_a_row_left_empty_is_read(tmp_path) -> None:
    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "Stripped", "one")

    notice.removed(path, {"Stripped"}, "Review this.\n", "markdown")

    assert notice.unread_ids(path) == []


def test_a_comment_the_file_never_held_keeps_its_row(tmp_path) -> None:
    """A comment written to another editor's unsaved buffer, or added after the strip, was
    never in the text the strip started from."""
    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "Stripped", "one")
    notice.replied(path, "A (Author)", "Elsewhere", "two")

    notice.removed(path, {"Stripped"}, "Review this.\n", "markdown")

    assert notice.unread_ids(path) == ["Elsewhere"]


def test_a_comment_whose_record_can_t_be_read_isn_t_taken_for_removed(tmp_path) -> None:
    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "Broken", "one")
    after = _commented("Broken").replace('"body": "b"', '"body": b')

    notice.removed(path, {"Broken"}, after, "markdown")

    assert notice.unread_ids(path) == ["Broken"]


def test_a_row_whose_update_failed_is_shown_by_the_next_change(tmp_path, monkeypatch) -> None:
    path, other = tmp_path / "a.md", tmp_path / "b.md"
    notice.replied(path, "A (Author)", "One", "one", lemon="claude:a")
    monkeypatch.setenv("FAKE_INBOX_DOWN", "1")
    with pytest.raises(host.Unavailable):
        notice.seen(path, ["One"])
    stale = inbox_rows()[notice.channel(path, "claude:a")]["status"]
    monkeypatch.delenv("FAKE_INBOX_DOWN")

    notice.replied(other, "A (Author)", "Two", "two", lemon="claude:a")

    assert stale == "unread"
    assert inbox_rows()[notice.channel(path, "claude:a")]["status"] == "read"
    assert notice.unread_ids(path) == []


def test_a_reply_posted_while_the_inbox_is_down_shows_once_it_is_back(
    tmp_path, monkeypatch
) -> None:
    path = tmp_path / "a.md"
    monkeypatch.setenv("FAKE_INBOX_DOWN", "1")
    with pytest.raises(host.Unavailable):
        notice.replied(path, "A (Author)", "One", "one", lemon="claude:a")
    monkeypatch.delenv("FAKE_INBOX_DOWN")

    notice.show_pending()

    row = inbox_rows()[notice.channel(path, "claude:a")]
    assert (row["status"], row["name"]) == ("unread", "↳ 💬 a.md · 1 unread")


def test_replies_the_person_dismissed_in_the_inbox_are_read(tmp_path) -> None:
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    subprocess.run(
        [
            os.environ["PITH_LEMONAID"],
            "inbox",
            "read",
            "--channel",
            notice.channel(path, "claude:a"),
        ],
        check=True,
    )

    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")

    assert notice.unread_ids(path) == ["Second"]
    assert inbox_rows()[notice.channel(path, "claude:a")]["name"] == "↳ 💬 a.md · 1 unread"


def test_a_writer_waits_for_another_s_row_to_show_before_showing_its_own(
    tmp_path, monkeypatch
) -> None:
    """Otherwise the later writer's row can land first and the earlier writer's stale count
    overwrite it."""
    first, second = tmp_path / "a.md", tmp_path / "b.md"
    shown: list[str] = []
    showing, carry_on = threading.Event(), threading.Event()
    real_show_row = host.show_row

    def show_row(channel, *args):
        if threading.current_thread().name == "first":
            showing.set()
            carry_on.wait(5)
        shown.append(channel)
        real_show_row(channel, *args)

    monkeypatch.setattr(host, "show_row", show_row)
    writing = threading.Thread(
        target=notice.replied, args=(first, "A (Author)", "One", "one"), name="first"
    )
    writing.start()
    showing.wait(5)
    other = threading.Thread(target=notice.replied, args=(second, "A (Author)", "Two", "two"))
    other.start()
    time.sleep(0.3)
    carry_on.set()

    writing.join(10)
    other.join(10)

    assert shown == [notice.channel(first), notice.channel(second)]
    assert notice.unread_ids(first) == ["One"]


def test_reading_never_waits_on_a_writer(tmp_path, monkeypatch) -> None:
    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "One", "one")
    showing, carry_on = threading.Event(), threading.Event()

    def slow_show_row(*args):
        showing.set()
        carry_on.wait(5)

    monkeypatch.setattr(host, "show_row", slow_show_row)
    writing = threading.Thread(target=notice.replied, args=(path, "A (Author)", "Two", "two"))
    writing.start()
    showing.wait(5)
    started = time.monotonic()

    snapshot = notice.unread_ids(path)

    waited = time.monotonic() - started
    carry_on.set()
    writing.join(10)
    assert snapshot == ["One", "Two"] and waited < 1  # committed before it is shown


class _Stopped(BaseException):
    """The writer's process ends here."""


@pytest.mark.parametrize("last_reply_read", [False, True])
def test_a_writer_that_stops_after_lemonaid_shows_its_row_leaves_it_pending(
    tmp_path, monkeypatch, last_reply_read
) -> None:
    """The change commits before lemonaid is asked, so a writer that stops after lemonaid
    shows the row, before it can mark the row shown, leaves it pending for the next one."""
    path = tmp_path / "a.md"
    if last_reply_read:
        notice.replied(path, "A (Author)", "One", "one", lemon="claude:a")
    real = host.read_row if last_reply_read else host.show_row

    def then_stop(*args):
        real(*args)
        raise _Stopped

    monkeypatch.setattr(host, "read_row" if last_reply_read else "show_row", then_stop)
    with pytest.raises(_Stopped):
        if last_reply_read:
            notice.seen(path, ["One"])
        else:
            notice.replied(path, "A (Author)", "One", "one", lemon="claude:a")
    shown = []
    monkeypatch.setattr(host, "show_row", lambda channel, *a: shown.append(channel))
    monkeypatch.setattr(host, "read_row", lambda channel, *a: shown.append(channel))

    notice.show_pending()

    assert notice.unread_ids(path) == ([] if last_reply_read else ["One"])
    assert shown == [notice.channel(path, "claude:a")]


def test_a_row_that_can_t_be_shown_doesn_t_hold_up_the_others(tmp_path, monkeypatch) -> None:
    broken, fine = tmp_path / "broken.md", tmp_path / "fine.md"
    real_show_row = host.show_row

    def refuse_one(channel, *args):
        if "broken" in channel:
            raise host.Unavailable("lemonaid refused it")
        real_show_row(channel, *args)

    monkeypatch.setattr(host, "show_row", refuse_one)
    with pytest.raises(host.Unavailable):
        notice.replied(broken, "A (Author)", "One", "one", lemon="claude:a")

    with pytest.raises(host.Unavailable):
        notice.replied(fine, "A (Author)", "Two", "two", lemon="claude:a")

    assert inbox_rows()[notice.channel(fine, "claude:a")]["status"] == "unread"


def test_a_reply_s_preview_is_one_short_line_a_command_can_carry(tmp_path) -> None:
    path = tmp_path / "a.md"

    notice.replied(
        path, "A\x00 (Author)", "One", "nul\x00 here\tand " + "x" * 500, lemon="claude:a"
    )

    message = inbox_rows()[notice.channel(path, "claude:a")]["message"]
    assert "\x00" not in message and "\t" not in message
    assert message.startswith("A (Author): nul here and xxx") and len(message) < 420


def test_a_snoozed_row_isn_t_taken_for_dismissed(tmp_path) -> None:
    import json
    import os

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    state = tmp_path / "fake-inbox.json"
    rows = json.loads(state.read_text())
    rows[notice.channel(path, "claude:a")]["status"] = "snoozed"
    state.write_text(json.dumps(rows))
    assert os.environ["FAKE_LEMONAID_STATE"] == str(state)

    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")

    assert notice.unread_ids(path) == ["First", "Second"]


def test_a_snooze_that_ran_out_isn_t_taken_for_dismissed(tmp_path) -> None:
    import json

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    state = tmp_path / "fake-inbox.json"
    rows = json.loads(state.read_text())
    rows[notice.channel(path, "claude:a")] |= {"status": "snoozed", "until": 0}
    state.write_text(json.dumps(rows))

    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")

    assert notice.unread_ids(path) == ["First", "Second"]


def test_reading_one_reply_doesn_t_bring_back_a_row_the_person_dismissed(tmp_path) -> None:
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")
    row = notice.channel(path, "claude:a")
    subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)

    notice.seen(path, ["First"])

    assert inbox_rows()[row]["status"] == "read"
    assert notice.unread_ids(path) == []


def test_lemonaid_s_command_keeps_the_lock_after_its_pith_process_dies(
    tmp_path, monkeypatch
) -> None:
    """Otherwise a newer writer shows its row first, and the dead process's command then
    lands a stale one that nothing is left pending to repair."""
    import os
    import signal
    import subprocess
    import sys

    path = tmp_path / "a.md"
    monkeypatch.setenv("FAKE_INBOX_DOWN", "1")
    with pytest.raises(host.Unavailable):
        notice.replied(path, "A (Author)", "One", "one", lemon="claude:a")
    monkeypatch.delenv("FAKE_INBOX_DOWN")
    slow = subprocess.Popen(
        [sys.executable, "-c", "from pith.comments import notice; notice.show_pending()"],
        env={**os.environ, "FAKE_INBOX_SLOW": "3"},
    )
    time.sleep(1.5)  # its `inbox add` is under way
    slow.send_signal(signal.SIGKILL)
    slow.wait()

    notice.seen(path, ["One"])

    time.sleep(2)  # anything the orphaned command was going to do is done
    assert inbox_rows()[notice.channel(path, "claude:a")]["status"] == "read"


def test_replaying_a_row_the_person_dismissed_since_leaves_it_dismissed(
    tmp_path, monkeypatch
) -> None:
    """The writer showed its row and stopped before marking it shown; the person then
    dismissed the row. Showing it again would bring back replies they put away."""
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    real_show_row = host.show_row

    def show_then_stop(*args):
        real_show_row(*args)
        raise _Stopped

    monkeypatch.setattr(host, "show_row", show_then_stop)
    with pytest.raises(_Stopped):
        notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")
    monkeypatch.setattr(host, "show_row", real_show_row)
    row = notice.channel(path, "claude:a")
    subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)

    notice.show_pending()

    assert inbox_rows()[row]["status"] == "read"
    assert notice.unread_ids(path) == []


def test_a_new_reply_reopens_a_dismissed_row_with_only_itself(tmp_path) -> None:
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    row = notice.channel(path, "claude:a")
    subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)

    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")

    assert (inbox_rows()[row]["status"], inbox_rows()[row]["name"]) == (
        "unread",
        "↳ 💬 a.md · 1 unread",
    )


@pytest.mark.parametrize("read_by", ["the inbox", "the panel"])
def test_a_new_reply_that_looks_like_a_dismissed_one_stays_unread(tmp_path, read_by) -> None:
    """The row's text is the same for both (author, first line, count of one); which
    replies the person put away is in the row's ids, not its text."""
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "Same first line.", lemon="claude:a")
    row = notice.channel(path, "claude:a")
    if read_by == "the inbox":
        subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)
    else:
        notice.seen(path, ["First"])

    notice.replied(path, "A (Author)", "Second", "Same first line.", lemon="claude:a")

    assert notice.unread_ids(path) == ["Second"]
    assert inbox_rows()[row]["status"] == "unread"


def test_a_dismissal_while_an_update_was_failing_keeps_only_the_reply_not_yet_shown(
    tmp_path, monkeypatch
) -> None:
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    monkeypatch.setenv("FAKE_INBOX_DOWN", "1")
    with pytest.raises(host.Unavailable):
        notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")
    monkeypatch.delenv("FAKE_INBOX_DOWN")
    row = notice.channel(path, "claude:a")
    subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)

    notice.show_pending()

    assert notice.unread_ids(path) == ["Second"]
    assert inbox_rows()[row]["name"] == "↳ 💬 a.md · 1 unread"


@pytest.mark.parametrize("gone_by", ["a strip", "reading it in the panel"])
def test_a_new_reply_that_reuses_a_gone_reply_s_id_is_unread(tmp_path, gone_by) -> None:
    """Ids are unique within a file only, so one can come back once its comment is gone; the
    row the old one left behind mustn't count the new one as dismissed (SolveMud, #661)."""
    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "Same", "one", lemon="claude:a")
    if gone_by == "a strip":
        notice.removed(path, {"Same"}, "Review this.\n", "markdown")
    else:
        notice.seen(path, ["Same"])
    row = notice.channel(path, "claude:a")
    read_before = inbox_rows()[row]["status"]

    notice.replied(path, "A (Author)", "Same", "a new one", lemon="claude:a")

    assert read_before == "read"
    assert notice.unread_ids(path) == ["Same"]
    assert (inbox_rows()[row]["status"], inbox_rows()[row]["name"]) == (
        "unread",
        "↳ 💬 a.md · 1 unread",
    )


def test_the_latest_unread_reply_leaves_out_one_dismissed_in_the_inbox(tmp_path) -> None:
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")
    row = notice.channel(path, "claude:a")
    subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)

    latest = notice.latest_reply(path, "claude:a")

    assert latest is None


def test_the_latest_unread_reply_is_the_newest_one_from_that_lemon(tmp_path) -> None:
    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")
    notice.replied(path, "B (Author)", "Third", "three", lemon="claude:b")

    assert notice.latest_reply(path, "claude:a") == notice.Reply("claude:a", "Second")


def test_the_latest_unread_reply_shows_no_pending_rows(tmp_path, monkeypatch) -> None:
    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")

    def failing() -> None:
        raise host.Unavailable("lemonaid inbox add: the inbox is down")

    monkeypatch.setattr(notice, "show_pending", failing)

    assert notice.latest_reply(path, "claude:a") == notice.Reply("claude:a", "First")


def test_with_no_lemon_named_the_latest_reply_comes_after_dismissals(tmp_path) -> None:
    import os
    import subprocess

    path = tmp_path / "a.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    notice.replied(path, "B (Author)", "Second", "two", lemon="claude:b")
    row = notice.channel(path, "claude:b")
    subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)

    latest = notice.latest_reply(path)

    assert latest == notice.Reply("claude:a", "First")
