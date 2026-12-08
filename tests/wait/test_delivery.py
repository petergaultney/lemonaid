import datetime
import os
import time

from lemonaid import po_box, po_box_config
from lemonaid.brief import doc_table
from lemonaid.messages import store
from lemonaid.watch import batch_wait, delivery

from ..po_box.shared import configure_po_box, keypair, public
from . import shared


def test_inbox_and_two_changed_files_arrive_in_one_batch(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    one.write_text("before")
    two.write_text("before")
    text = (
        shared.BRIEF
        + f"- `lemonaid watch file --wait {one} --interval .01 --quiet 0`\n- `lemonaid watch file --wait {two} --interval .01 --quiet 0`\n"
    )
    sent = []
    # Quiet long enough for both files' watchers to report on a loaded machine.
    _path, inbox, root, stop, thread, errors = shared.start(tmp_path, text, sent.append, quiet=1)
    try:
        shared.eventually(lambda: len(list((root / "file").glob("*.reported.json"))) == 2)
        assert sent == []
        one.write_text("after")
        two.write_text("after")
        store.send(inbox, "Please read both", "other.IndexElf")
        thread.join(5)
        assert not thread.is_alive()
        assert len(sent) == 1 and not errors
        assert str(one) in sent[0] and str(two) in sent[0] and "Please read both" in sent[0]
        headline = delivery.label_of(sent[0]).strip()
        assert sorted(headline.split("; ")) == ["mail from IndexElf", "one changed", "two changed"]
        assert store.pending_count(inbox) == 0
    finally:
        stop.set()
        thread.join(5)


def test_failed_delivery_keeps_file_cursor_and_inbox_pending(tmp_path):
    file = tmp_path / "source"
    file.write_text("before")
    text = shared.BRIEF + f"- `lemonaid watch file --wait {file} --interval .01 --quiet 0`\n"

    def fail(message):
        raise delivery.Failed("queue refused")

    path, inbox, root, stop, thread, errors = shared.start(tmp_path, text, fail)
    try:
        shared.eventually(lambda: bool(list((root / "file").glob("*.json"))))
        cursor = next((root / "file").glob("*.json"))
        before = cursor.read_text()
        file.write_text("after")
        store.send(inbox, "Still pending", "other.IndexElf")
        thread.join(5)
        assert not thread.is_alive() and errors
        assert store.pending_count(inbox) == 1
        assert cursor.read_text() == before
        sent = []
        batch_wait.wait(
            path,
            inbox,
            root,
            "",
            sent.append,
            lambda: True,
            cwd=tmp_path,
            interval=0.01,
            quiet=0.01,
        )
        assert len(sent) == 1 and str(file) in sent[0] and "Still pending" in sent[0]
    finally:
        stop.set()
        thread.join(5)


def test_doc_burst_lists_every_thread_even_when_done(tmp_path):
    doc = tmp_path / "review.md"
    doc.write_text("body\n")
    text = doc_table.add(
        shared.BRIEF.replace("Brief-ID:", "Status: done\n\nBrief-ID:"), doc, "Review"
    )
    text += (
        f'- `lemonaid watch doc --wait {doc} --quiet .08 --interval .01 --me "Author (IndexElf)"`\n'
    )
    sent = []
    _path, _inbox, root, stop, thread, errors = shared.start(tmp_path, text, sent.append)
    try:
        shared.eventually(lambda: (root / "doc").exists())
        for index in range(5):
            doc.write_text(
                doc.read_text() + f'\n{{{{authorId="human" author="Human">>question {index}<<}}}}\n'
            )
            time.sleep(0.02)
            assert sent == []
        thread.join(5)
        assert not thread.is_alive() and not errors
        assert len(sent) == 1
        assert all(f"question {index}" in sent[0] for index in range(5))
    finally:
        stop.set()
        thread.join(5)


def test_a_doc_burst_continues_while_its_event_waits_for_batch_delivery(tmp_path):
    doc = tmp_path / "review.md"
    doc.write_text("body\n")
    text = shared.BRIEF + f"- `lemonaid watch doc --wait {doc} --quiet .02 --interval .01`\n"
    sent = []
    _path, _inbox, root, stop, thread, errors = shared.start(tmp_path, text, sent.append)
    try:
        shared.eventually(lambda: (root / "doc").exists())
        doc.write_text(doc.read_text() + '\n{{authorId="human" author="Human">>first<<}}\n')
        # The scout waits for the batch acknowledgement after the doc settles.
        time.sleep(0.04)
        assert sent == []
        doc.write_text(doc.read_text() + '\n{{authorId="human" author="Human">>second<<}}\n')
        thread.join(5)
        assert not thread.is_alive() and not errors
        assert len(sent) == 1 and "first" in sent[0] and "second" in sent[0]
    finally:
        stop.set()
        thread.join(5)


def test_a_settling_doc_does_not_delay_inbox_delivery(tmp_path):
    doc = tmp_path / "writing.md"
    doc.write_text("body\n")
    text = shared.BRIEF + f"- `lemonaid watch doc --wait {doc} --quiet 2 --interval .01`\n"
    sent = []
    _path, inbox, root, stop, thread, errors = shared.start(tmp_path, text, sent.append)
    try:
        shared.eventually(lambda: (root / "doc").exists())
        doc.write_text(doc.read_text() + '\n{{authorId="human" author="Human">>draft<<}}\n')
        store.send(inbox, "urgent message", "other.IndexElf")
        thread.join(1.5)  # under the doc's 2s quiet period
        assert not thread.is_alive() and not errors
        assert len(sent) == 1 and "urgent message" in sent[0]
        assert "draft" not in sent[0]
    finally:
        stop.set()
        thread.join(5)


def test_deleting_a_doc_with_a_pending_event_does_not_stop_inbox_delivery(tmp_path):
    doc = tmp_path / "deleted.md"
    doc.write_text('{{authorId="human" author="Human">>question<<}}')
    text = shared.BRIEF + f"- `lemonaid watch doc --wait {doc} --quiet 0 --interval .01`\n"
    sent = []
    _path, inbox, root, stop, thread, errors = shared.start(tmp_path, text, sent.append)
    try:
        shared.eventually(lambda: (root / "doc").exists())
        time.sleep(0.01)
        doc.unlink()
        store.send(inbox, "still here", "other.IndexElf")
        thread.join(5)
        assert not thread.is_alive() and not errors
        assert len(sent) == 1 and "still here" in sent[0]
    finally:
        stop.set()
        thread.join(5)


_BOXED = shared.BRIEF.replace("Brief-ID: task.IndexElf\n", "Brief-ID: task.IndexElf\nPO box: yes\n")


def _box(root):
    return po_box.cards.registered(root, "sam", "task.IndexElf")


def test_po_box_mail_arrives_labeled_and_is_marked_read(tmp_path, monkeypatch):
    root = configure_po_box(monkeypatch, tmp_path)
    sent = []
    _path, mailbox, _root, stop, thread, errors = shared.start(tmp_path, _BOXED, sent.append)
    try:
        shared.eventually(lambda: _box(root) is not None)
        card = _box(root)
        po_box.inbox.send(card.inbox, "From a teammate", "kim: other.AuditInk")
        thread.join(5)
        assert not thread.is_alive() and not errors
        assert sent[0].startswith(f"[po-box] {po_box.inbox.LABEL}") and "From a teammate" in sent[0]
        assert delivery.label_of(sent[0]).strip() == "PO box mail"
        assert po_box.inbox.pending(card.inbox) == []
        assert len(list((card.inbox / po_box.inbox.READ).glob("*.md"))) == 1
        assert len(list((mailbox / "done").glob("*.md"))) == 1
    finally:
        stop.set()
        thread.join(5)


def test_an_idle_watcher_renews_its_po_box(tmp_path, monkeypatch):
    root = configure_po_box(monkeypatch, tmp_path)
    nearly = (
        datetime.datetime.now(datetime.UTC) - po_box.cards.LIFETIME + datetime.timedelta(hours=1)
    )
    card = po_box.cards.register(root, "sam", "task.IndexElf", "task", "", nearly)
    _path, _mailbox, _root, stop, thread, _errors = shared.start(tmp_path, _BOXED, [].append)
    try:
        shared.eventually(lambda: po_box.cards.read(card.folder).expires > card.expires)
    finally:
        stop.set()
        thread.join(5)


def test_a_watcher_without_the_toggle_closes_the_box(tmp_path, monkeypatch):
    root = configure_po_box(monkeypatch, tmp_path)
    card = po_box.cards.register(
        root, "sam", "task.IndexElf", "task", "", datetime.datetime.now(datetime.UTC)
    )
    _path, _mailbox, _root, stop, thread, _errors = shared.start(tmp_path, shared.BRIEF, [].append)
    try:
        shared.eventually(lambda: not card.folder.exists())
    finally:
        stop.set()
        thread.join(5)


def test_a_signed_message_in_two_shared_folders_is_delivered_once_then_held_as_a_copy(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))
    now = datetime.datetime.now(datetime.UTC)
    first, second = (
        po_box.cards.register(tmp_path / root, "sam", "plan.BlessBar", "Plan", "", now)
        for root in ("mine", "team")
    )
    key = keypair(tmp_path / "keys", "ada")
    sent = po_box.inbox.send(
        first.inbox, "Once only", "ada", "", first.address, po_box.seal.Signer("ada", key)
    )
    (second.inbox / sent.name).write_text(sent.read_text())
    local = tmp_path / "mailbox" / "plan.BlessBar"
    judge = po_box.verdict.judge(
        po_box_config.PoBoxConfig(trust=frozenset({"ada"})), local, lambda login: public(key)
    )

    [(path, text, kept)] = batch_wait._messages(local, (first.inbox, second.inbox), judge, 30, "")
    assert "(verified)" in text
    po_box.inbox.claim(path, local, 7, text, kept)

    [(_, again, _)] = batch_wait._messages(local, (first.inbox, second.inbox), judge, 30, "")
    assert "held back as forged: it is a copy of a message already received" in again


def test_a_notice_names_its_kept_file_when_an_earlier_claim_in_the_batch_expires_an_old_one(
    tmp_path,
):
    now = datetime.datetime.now(datetime.UTC)
    card = po_box.cards.register(tmp_path / "team", "sam", "plan.BlessBar", "Plan", "", now)
    old = card.inbox / po_box.inbox.READ / "b.md"
    old.parent.mkdir()
    old.write_text("an old message by that name")
    stale = time.time() - 8 * 86400
    os.utime(old, (stale, stale))
    po_box.inbox.send(card.inbox, "ordinary", "ada")  # sorts first, so its claim expires b.md
    (card.inbox / "b.md").write_bytes(b"\xff not text")
    local = tmp_path / "mailbox" / "plan.BlessBar"

    messages = batch_wait._messages(local, (card.inbox,), po_box.verdict.unjudged, 30, "")
    for path, text, kept in messages:
        po_box.inbox.claim(path, local, 7, text, kept)

    [notice] = [text for path, text, _ in messages if path.name == "b.md"]
    named = card.inbox / po_box.inbox.READ / "b.copy-1.md"
    assert notice.endswith(f"It is at {named}.\n") and named.read_bytes() == b"\xff not text"


def test_a_batch_says_whether_it_holds_mailbox_mail(tmp_path):
    sent = []
    _path, mailbox, _root, stop, thread, errors = shared.start(tmp_path, shared.BRIEF, sent.append)
    try:
        store.send(mailbox, "Memory is low.", "other.IndexElf")
        thread.join(5)
        assert not thread.is_alive() and not errors
        assert [delivery.has_mail(each) for each in sent] == [True]
        assert not delivery.has_mail(delivery.Labeled("batch", "a PR event"))
    finally:
        stop.set()
        thread.join(5)


def test_a_steered_batch_waits_with_its_mailbox_unlocked_before_claiming_its_mail(tmp_path):
    seen = []

    def deliver(message):
        def settle():
            with store.receive_lock(mailbox, wait=False) as held:
                pass
            taken = store.take_next(mailbox) if held else None  # the turn reads its mailbox
            seen.append((held, store.peek_next(mailbox) is not None, taken is not None))

        return settle

    mailbox = store.mailbox_for_id("task.IndexElf")
    store.send(mailbox, "Memory is low.", "other.IndexElf")
    store.send(mailbox, "When you can.", "other.IndexElf")
    _path, _mailbox, _root, stop, thread, errors = shared.start(tmp_path, shared.BRIEF, deliver)
    try:
        thread.join(5)
        assert not thread.is_alive() and not errors
        assert seen == [(True, True, True)]
        assert store.peek_next(mailbox) is None and len(list((mailbox / "done").glob("*.md"))) == 2
    finally:
        stop.set()
        thread.join(5)
