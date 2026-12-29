"""A chat room as a front end: showing a lemon does nothing, and prompting it sends the text
through the gateway's `chat.send`."""

import json
import stat
import typing as ty
from pathlib import Path

import pytest

from lemonaid.config import Config
from lemonaid.front_end import openclaw_chat, pick
from lemonaid.harness.openclaw import gateway, sessions
from lemonaid.inbox import db

KEY = "agent:garden:matrix:channel:!g4rd3n:grove.example"


def test_showing_a_chat_lemon_does_nothing():
    assert openclaw_chat.terminal().show({"session_key": KEY}, Config(), None) is False


def test_the_chat_front_end_prompts_but_never_starts():
    found = pick.named(openclaw_chat.NAME)

    assert found is not None
    assert found.terminal.name == openclaw_chat.NAME
    assert found.start is None and found.prompt is openclaw_chat.prompt
    assert found.terminal.exists("/dev/ttys1", None, None) is None


def _row(channel: str) -> db.Notification:
    with db.connect() as conn:
        return db.register_working(conn, channel, "", switch_source=openclaw_chat.NAME)


def test_prompt_sends_the_text_with_chat_send(tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    cli = tmp_path / "openclaw"
    cli.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"open({str(log)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "print(json.dumps({'runId': 'r', 'status': 'started'}))\n"
    )
    cli.chmod(cli.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(sessions, "cli", lambda: str(cli))

    assert openclaw_chat.prompt(_row(f"openclaw:{KEY}"), Config(), "how is the deck?") == ""

    argv = json.loads(log.read_text())
    assert argv[:3] == ["gateway", "call", "chat.send"]
    params = json.loads(argv[argv.index("--params") + 1])
    assert (params["sessionKey"], params["message"]) == (KEY, "how is the deck?")
    assert params["idempotencyKey"]


def test_prompt_says_why_when_the_gateway_refuses(tmp_path, monkeypatch):
    cli = tmp_path / "openclaw"
    cli.write_text("#!/bin/sh\necho 'gateway down' >&2\nexit 1\n")
    cli.chmod(cli.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(sessions, "cli", lambda: str(cli))

    assert (
        openclaw_chat.prompt(_row(f"openclaw:{KEY}"), Config(), "hi")
        == "chat.send failed: gateway down"
    )


def _gateway(tmp_path, monkeypatch, answer: dict):
    log = tmp_path / "calls.jsonl"
    cli = tmp_path / "openclaw"
    cli.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"open({str(log)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        f"print(json.dumps({answer!r}))\n"
    )
    cli.chmod(cli.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(sessions, "cli", lambda: str(cli))
    return log


def test_interrupt_aborts_the_sessions_turn_with_chat_abort(tmp_path, monkeypatch):
    log = _gateway(tmp_path, monkeypatch, {"ok": True, "aborted": True, "runIds": ["r"]})

    assert openclaw_chat.interrupt(_row(f"openclaw:{KEY}")) == ""

    argv = json.loads(log.read_text())
    assert argv[:3] == ["gateway", "call", "chat.abort"]
    assert json.loads(argv[argv.index("--params") + 1]) == {"sessionKey": KEY}


def test_interrupt_says_so_when_no_turn_was_running(tmp_path, monkeypatch):
    _gateway(tmp_path, monkeypatch, {"ok": True, "aborted": False, "runIds": []})

    assert openclaw_chat.interrupt(_row(f"openclaw:{KEY}")) == "no turn was running"


_ARCHIVED = gateway.Refused(
    f'INVALID_REQUEST: Session "{KEY}" is archived. Restore it before starting new work.'
)


def _archiving_gateway(monkeypatch, refusals: int, listed: list[dict] | None = None) -> list[tuple]:
    """Make `chat.send` refuse as archived *refusals* times, then succeed; returns the calls."""
    calls: list[tuple] = []
    refused = iter([_ARCHIVED] * refusals)

    def call(cli, method, params, timeout, by_cli=True):
        calls.append((method, params))
        if method == "chat.send" and (error := next(refused, None)):
            raise error

        if method == "sessions.list":
            return {"sessions": listed or []}

        return {}

    monkeypatch.setattr(gateway, "call", call)
    return calls


_LISTED = [{"key": KEY, "sessionId": "sid-1", "lifecycleRevision": "rev-1"}]


def test_send_restoring_restores_an_archived_session_and_sends_once_more(monkeypatch):
    calls = _archiving_gateway(monkeypatch, 1, _LISTED)

    assert openclaw_chat.send_restoring(KEY, "hello") == ""

    assert [method for method, _ in calls] == [
        "chat.send",
        "sessions.list",
        "sessions.patch",
        "chat.send",
    ]
    assert calls[2][1] == {
        "key": KEY,
        "archived": False,
        "expectedSessionId": "sid-1",
        "expectedLifecycleRevision": "rev-1",
    }
    assert [params["message"] for method, params in calls if method == "chat.send"] == ["hello"] * 2


def test_send_restoring_does_not_loop_when_the_resend_is_refused_too(monkeypatch):
    calls = _archiving_gateway(monkeypatch, 2, _LISTED)

    assert "is archived" in openclaw_chat.send_restoring(KEY, "hello")

    assert [method for method, _ in calls].count("chat.send") == 2
    assert [method for method, _ in calls].count("sessions.patch") == 1


def test_send_restoring_leaves_other_refusals_alone(monkeypatch):
    calls: list[str] = []

    def call(cli, method, params, timeout, by_cli=True):
        calls.append(method)
        raise gateway.Refused("INVALID_REQUEST: message too long")

    monkeypatch.setattr(gateway, "call", call)

    assert (
        openclaw_chat.send_restoring(KEY, "hello")
        == "chat.send failed: INVALID_REQUEST: message too long"
    )
    assert calls == ["chat.send"]


def test_prompt_does_not_restore_an_archived_session(monkeypatch):
    calls = _archiving_gateway(monkeypatch, 1, _LISTED)

    assert "is archived" in openclaw_chat.prompt(_row(f"openclaw:{KEY}"), Config(), "mail wake")
    assert [method for method, _ in calls] == ["chat.send"]


def test_each_file_hears_the_key_of_the_send_it_goes_in(tmp_path, monkeypatch):
    (tmp_path / "a.png").write_bytes(b"png")
    heard, asked = [], []
    monkeypatch.setattr(
        openclaw_chat.gateway, "call", lambda cli, method, params, *a, **k: asked.append(params)
    )

    class Told(_File):
        def sent(self, key: str, position: int) -> None:
            heard.append((key, position))

    files = [Told("a.png", "image/png", tmp_path / "a.png")] * 2

    assert (
        openclaw_chat.typed(_row(f"openclaw:{KEY}"), Config(), "look", files, "in the folder") == ""
    )

    key = asked[0]["idempotencyKey"]
    assert heard == [(key, 0), (key, 1)]


def test_typed_text_goes_with_its_files_as_chat_send_takes_them(tmp_path, monkeypatch):
    image, doc = tmp_path / "a.png", tmp_path / "b.pdf"
    image.write_bytes(b"png")
    doc.write_bytes(b"pdf")
    sent = []
    monkeypatch.setattr(openclaw_chat, "_send_restoring", lambda *args: sent.append(args[:3]))
    files = [_File("a.png", "image/png", image), _File("b.pdf", "application/pdf", doc)]

    assert (
        openclaw_chat.typed(_row(f"openclaw:{KEY}"), Config(), "look", files, "in the folder") == ""
    )

    assert sent == [
        (
            KEY,
            "look",
            [
                {"type": "image", "mimeType": "image/png", "fileName": "a.png", "content": "cG5n"},
                {
                    "type": "file",
                    "mimeType": "application/pdf",
                    "fileName": "b.pdf",
                    "content": "cGRm",
                },
            ],
        )
    ]


class _File(ty.NamedTuple):
    name: str
    mime: str
    path: Path

    def sent(self, key: str, position: int) -> None:
        pass

    def lent(self) -> None:
        self.path.with_suffix(".lent").touch()


def _typed_to(monkeypatch, tmp_path, *errors: OSError | None) -> tuple[str, list[tuple], bool]:
    """What `typed` says of a photo when the gateway answers each send with the next of *errors*,
    the sends as (message, whether it carried files, by_cli), and whether the photo was lent."""
    photo = tmp_path / "a.jpg"
    photo.write_bytes(b"jpg")
    answers, sends = iter(errors), []

    def call(cli, method, params, timeout, by_cli=True):
        if method != "chat.send":
            return {"sessions": _LISTED}

        sends.append((params["message"], "attachments" in params, by_cli))
        if error := next(answers):
            raise error
        return {}

    monkeypatch.setattr(gateway, "call", call)
    files = [_File("a.jpg", "image/jpeg", photo)]
    said = openclaw_chat.typed(_row(f"openclaw:{KEY}"), Config(), "look", files, "in the folder")
    return said, sends, photo.with_suffix(".lent").exists()


_IMAGE_REFUSED = gateway.Refused(
    "INVALID_REQUEST: Error: attachment a.jpg: image exceeds size limit (7000000 > 6291456 bytes)"
)
_EMBEDDED, _FOLDER = ("look", True, False), ("in the folder", False, False)


def test_files_the_gateway_takes_go_in_the_message(monkeypatch, tmp_path):
    assert _typed_to(monkeypatch, tmp_path, None) == ("", [_EMBEDDED], False)


@pytest.mark.parametrize(
    "error",
    [
        gateway.TooLarge("too large"),
        _IMAGE_REFUSED,
        gateway.Refused("INVALID_REQUEST: Error: attachment it is archived.jpg: image exceeds"),
        gateway.Refused("INVALID_REQUEST: UnsupportedAttachmentError: attachment a.jpg: empty"),
    ],
)
def test_files_the_gateway_wont_take_go_as_their_folder(monkeypatch, tmp_path, error):
    assert _typed_to(monkeypatch, tmp_path, error, None) == ("", [_EMBEDDED, _FOLDER], True)


def test_an_archived_session_is_restored_before_its_files_go_as_their_folder(monkeypatch, tmp_path):
    said = _typed_to(monkeypatch, tmp_path, _ARCHIVED, _IMAGE_REFUSED, None)

    assert said == ("", [_EMBEDDED, _EMBEDDED, _FOLDER], True)


@pytest.mark.parametrize(
    "error",
    [
        gateway.Refused("UNAVAILABLE: agent is busy"),
        gateway.Refused("INVALID_REQUEST: no room for attachment a.jpg: agent is busy"),
        OSError("the gateway connection dropped"),
    ],
)
def test_a_failure_that_isnt_about_the_files_is_reported_and_not_sent_again(
    monkeypatch, tmp_path, error
):
    said = _typed_to(monkeypatch, tmp_path, error)

    assert said == (f"chat.send failed: {error}", [_EMBEDDED], False)


def test_a_folder_the_gateway_refuses_too_is_reported_and_not_lent(monkeypatch, tmp_path):
    said = _typed_to(monkeypatch, tmp_path, _IMAGE_REFUSED, gateway.Refused("UNAVAILABLE: gone"))

    assert said == ("chat.send failed: UNAVAILABLE: gone", [_EMBEDDED, _FOLDER], False)
