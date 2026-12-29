"""Which kept files a conversation's messages sent."""

import base64

from lemonaid.conversation import entry
from lemonaid.stand import attachments, sent_attachments


def _save() -> str:
    saved = attachments.save("a.png", "image/png", base64.b64encode(b"png").decode())
    assert isinstance(saved, dict)
    return saved["id"]


def test_a_path_in_a_message_names_a_file_only_while_it_is_kept():
    kept, gone = _save(), _save()
    paths = [each.path for each in attachments.found([kept, gone])]
    attachments.drop(gone)

    _, found = sent_attachments.of(
        "claude:1", [entry.Entry(entry.USER, f"look- {paths[0]}- {paths[1]}", "")]
    )

    assert found == [kept]


def test_a_file_lent_in_its_folder_is_named_while_it_is_kept():
    kept, gone = _save(), _save()
    text = attachments.in_folder("look", attachments.found([kept, gone]))
    attachments.drop(gone)

    _, found = sent_attachments.of("openclaw:1", [entry.Entry(entry.USER, text, "")])

    assert found == [kept]


def test_a_message_recorded_by_name_takes_the_files_noted_with_its_send():
    first, second, _unsent = _save(), _save(), _save()
    key = "d59ed73a-43ee-4d91-b596-63b8cd02e626"
    for position, each in enumerate(attachments.found([first, second])):
        each.sent(key, position)
    two = (("a.png", 3), ("a.png", 3))

    shown, found = sent_attachments.of(
        "claude:1",
        [
            entry.Entry(entry.USER, "", "", files=two, send=key),
            entry.Entry(entry.USER, "", "", files=two, send="another client's"),
        ],
    )

    assert [each["files"] for each in shown] == [
        [("a.png", 3, first), ("a.png", 3, second)],
        [("a.png", 3, ""), ("a.png", 3, "")],
    ]
    assert found == [first, second]
