"""A lemon's page in the web grove: what it shows, and which way typed text goes in."""

import argparse
import base64
import json
import re
import time

import pytest

from lemonaid import groups
from lemonaid.brief import archive, attached, identity, pr
from lemonaid.brief import store as brief_store
from lemonaid.config import Config
from lemonaid.front_end import interface, pick
from lemonaid.grove import model
from lemonaid.harness.openclaw import turns
from lemonaid.inbox import db
from lemonaid.messages import tell_delivery
from lemonaid.pages import state, store
from lemonaid.pages.comments import log
from lemonaid.send_file import cli as send_file_cli
from lemonaid.stand import attachments, lemon, stops, vault_notes

CHANNEL = "claude:abc"


@pytest.fixture
def worker(tmp_path):
    transcript = tmp_path / "abc.jsonl"
    transcript.write_text(
        json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {"content": "hi"}})
        + "\n"
    )
    path = brief_store.briefs_dir() / "worker.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Worker\n")
    with db.connect() as conn:
        db.register_working(
            conn,
            CHANNEL,
            "",
            name="worker",
            metadata={"transcript_path": str(transcript)},
            switch_source="tmux",
        )
        attached.attach(conn, CHANNEL, path)
    return path


def test_view_shows_the_brief_and_how_text_goes_in(worker):
    shown = lemon.view(CHANNEL, Config(), pr.no_state)

    assert (shown["name"], shown["how"]) == ("worker", "tmux")
    assert "Worker" in shown["brief"]["sections"][0]["card"]  # drawn as the inbox's brief pane
    assert "<span style=" in shown["brief"]["sections"][0]["card"]
    assert shown["pinned"] is False
    assert shown["brief"]["digest"] == vault_notes.digest(worker.read_text())
    assert "blocked" in {s["name"] for s in shown["statuses"]}  # the header's colors


def test_a_lemon_with_no_brief_gets_the_card_one_with_a_brief_gets():
    with db.connect() as conn:
        db.register_working(
            conn,
            "claude:loose",
            "",
            name="loose",
            metadata={
                "model": "claude-opus-5-5",
                "tmux_session": "grove",
                "tmux_window": "2",
                "git_branch": "fix/thing",
            },
        )

    shown = lemon.view("claude:loose", Config(), pr.no_state)

    assert (shown["brief_path"], shown["brief_id"]) == ("", "")
    [section] = shown["brief"]["sections"]
    assert all(
        part in section["card"]
        for part in ("loose", "Opus 5.5", "grove:2", "fix/thing", "no brief")
    )
    assert section["body"] == "No brief attached."
    assert shown["brief"]["files"] == ""


def test_the_page_shows_and_is_told_when_its_lemon_is_mid_turn(worker):
    before = lemon.mark(CHANNEL)
    assert lemon.view(CHANNEL, Config(), pr.no_state)["working"] is False

    with db.connect() as conn:
        db.record_turn(conn, CHANNEL, time.time())

    assert lemon.view(CHANNEL, Config(), pr.no_state)["working"] is True
    assert lemon.mark(CHANNEL) != before


def test_the_page_lists_its_briefs_pages_and_is_told_when_one_is_replaced(worker, tmp_path):
    source = tmp_path / "chart.html"
    source.write_text("<title>Cost by week</title>")
    assert lemon.view(CHANNEL, Config(), pr.no_state)["pages"] == []
    before = lemon.mark(CHANNEL)

    page, _ = store.add("worker", "cost", source)

    assert lemon.view(CHANNEL, Config(), pr.no_state)["pages"] == [
        {
            "name": "cost",
            "title": "Cost by week",
            "token": state.token("worker", "cost"),
            "changed": str(page.changed),
            "latest": str(page.changed),
            "new": True,
        }
    ]
    assert lemon.mark(CHANNEL) != before


def test_a_page_opened_on_any_device_is_no_longer_new_until_it_is_replaced(worker, tmp_path):
    source = tmp_path / "chart.html"
    source.write_text("<title>Cost by week</title>")
    page, _ = store.add("worker", "cost", source)
    before = lemon.mark(CHANNEL)

    assert lemon.page_seen(state.token("worker", "cost"), str(page.changed)) == ""

    assert lemon.view(CHANNEL, Config(), pr.no_state)["pages"][0]["new"] is False
    assert lemon.mark(CHANNEL) != before
    assert lemon.page_seen("not-a-token", "1") == "no such page"

    source.write_text("<title>Cost by week, again</title>")
    store.add("worker", "cost", source)
    assert lemon.view(CHANNEL, Config(), pr.no_state)["pages"][0]["new"] is True


def test_a_lemons_answer_makes_a_page_new_and_a_persons_comment_does_not(worker, tmp_path):
    source = tmp_path / "chart.html"
    source.write_text("<title>Cost by week</title>")
    page, _ = store.add("worker", "cost", source)
    token = state.token("worker", "cost")
    shown = lambda: lemon.view(CHANNEL, Config(), pr.no_state)["pages"][0]  # noqa: E731
    lemon.page_seen(token, shown()["latest"])

    asked = log.add(page, "Ada", "why?")[0]
    assert asked and shown()["new"] is False
    before = lemon.mark(CHANNEL)

    log.add(page, "Pine", "a backfill", asked["id"], by="lemon")
    assert shown()["new"] is True and lemon.mark(CHANNEL) != before
    lemon.page_seen(token, shown()["latest"])
    assert shown()["new"] is False


def test_an_idle_page_doesnt_read_its_comments_again(worker, tmp_path, monkeypatch):
    source = tmp_path / "chart.html"
    source.write_text("<title>Cost by week</title>")
    page, _ = store.add("worker", "cost", source)
    asked = log.add(page, "Ada", "why?")[0]
    before = lemon.mark(CHANNEL)
    reads = []
    read = log.read
    monkeypatch.setattr(log, "read", lambda page: reads.append(page) or read(page))

    assert lemon.mark(CHANNEL) == before and reads == []
    log.add(page, "Pine", "a backfill", asked["id"], by="lemon")
    reads.clear()
    assert lemon.mark(CHANNEL) != before and len(reads) == 1


def test_talk_reads_the_conversation(worker):
    said = lemon.talk(CHANNEL)

    assert [each["text"] for each in said["entries"]] == ["hi"]
    assert said["conversation_problem"] == ""
    assert lemon.talk("claude:gone") == {"error": "No live lemon on claude:gone"}


def test_talk_names_the_kept_files_entries_sent(worker, monkeypatch):
    def save() -> str:
        return attachments.save("a.png", "image/png", base64.b64encode(b"png").decode())["id"]

    typed, first, second, _draft = save(), save(), save(), save()
    key = "d59ed73a-43ee-4d91-b596-63b8cd02e626"
    for position, each in enumerate(attachments.found([first, second])):
        each.sent(key, position)
    entry = lemon.conversation.entry
    two = (("a.png", 3), ("a.png", 3))
    said = [
        entry.Entry(entry.USER, f"Attached file:\n- {attachments.found([typed])[0].path}", ""),
        entry.Entry(entry.USER, "", "", files=two, send=key),
        entry.Entry(entry.USER, "", "", files=two, send="another client's"),
    ]
    monkeypatch.setattr(lemon, "_unless_unchanged", lambda row: said)

    talked = lemon.talk(CHANNEL)

    assert talked["kept"] == [typed, first, second]
    assert talked["entries"][1]["files"] == [("a.png", 3, first), ("a.png", 3, second)]
    assert talked["entries"][2]["files"] == [("a.png", 3, ""), ("a.png", 3, "")]


@pytest.mark.parametrize("channel", ["codex:abc", "opencode:abc"])
def test_a_file_a_lemon_sent_shows_whether_or_not_its_conversation_can_be_read(channel, tmp_path):
    with db.connect() as conn:
        db.register_working(conn, channel, "", name="w", metadata={}, switch_source="tmux")
    source = tmp_path / "s.txt"
    source.write_text("hi")
    send_file_cli.cmd_send_file(
        argparse.Namespace(files=[str(source)], caption="here", channel=channel)
    )

    talked = lemon.talk(channel)

    assert [(each["text"], each["files"][0][0]) for each in talked["entries"]] == [
        ("here", "s.txt")
    ]


def test_talk_reads_a_conversation_again_only_once_it_changed(worker, monkeypatch, tmp_path):
    reads = []
    real = lemon.conversation.claude.read
    monkeypatch.setattr(lemon.conversation.claude, "read", lambda *a: reads.append(1) or real(*a))
    transcript = tmp_path / "abc.jsonl"

    lemon.talk(CHANNEL)
    lemon.talk(CHANNEL)
    with transcript.open("a") as f:
        f.write(
            json.dumps(
                {"type": "user", "origin": {"kind": "human"}, "message": {"content": "again"}}
            )
            + "\n"
        )
    said = lemon.talk(CHANNEL)

    assert len(reads) == 2
    assert [each["text"] for each in said["entries"]] == ["hi", "again"]


def test_an_openclaw_turn_that_failed_changes_its_page(monkeypatch):
    monkeypatch.setattr(lemon.conversation.openclaw, "mark", lambda *_args: "history")
    with db.connect() as conn:
        db.register_working(conn, "openclaw:agent:main:probe", "", name="probe")
    before = lemon.mark("openclaw:agent:main:probe")

    turns.note(
        {
            "stream": "lifecycle",
            "sessionKey": "agent:main:probe",
            "runId": "r1",
            "ts": 1000,
            "data": {"phase": "error", "error": "rate limited"},
        }
    )

    assert lemon.mark("openclaw:agent:main:probe") != before


def test_view_of_a_lemon_that_isnt_there():
    assert lemon.view("claude:gone", Config(), pr.no_state) == {
        "error": "No live lemon on claude:gone"
    }


def test_say_types_through_the_front_end(worker, monkeypatch):
    typed = []
    found = pick.named("tmux")
    assert found is not None
    prompt = lambda row, config, text: typed.append((row.channel, text)) or ""  # noqa: E731
    monkeypatch.setattr(
        lemon.pick,
        "named",
        lambda name: interface.FrontEnd(found.terminal, found.open_beside, None, prompt),
    )

    with db.connect() as conn:
        db.mark_unread_for_channel(conn, CHANNEL)

    assert lemon.say(CHANNEL, "go on", Config()) == ""
    assert typed == [(CHANNEL, "go on")]
    with db.connect() as conn:
        assert not db.get_by_channel(conn, CHANNEL, unread_only=False).is_unread


def test_say_sends_mail_when_the_front_end_cant_type(worker, monkeypatch):
    sent = []

    def deliver(to, body, sender, wake_it):
        sent.append((to.lemon_id, body, sender.endswith("(web grove)")))
        return tell_delivery.Delivery(worker, "", True, False, "listening")

    monkeypatch.setattr(tell_delivery, "deliver", deliver)
    monkeypatch.setattr(lemon.pick, "named", lambda name: None)

    assert lemon.say(CHANNEL, "when you can", Config()) == ""
    assert [(body, web) for _, body, web in sent] == [("when you can", True)]
    assert lemon.view(CHANNEL, Config(), pr.no_state)["how"] == lemon.MAIL


def _refusing_front_end(monkeypatch):
    found = pick.named("tmux")
    assert found is not None
    refuse = lambda row, config, text: "pane %1 doesn't show an empty prompt"  # noqa: E731
    monkeypatch.setattr(
        lemon.pick,
        "named",
        lambda name: interface.FrontEnd(found.terminal, found.open_beside, None, refuse),
    )


def test_say_queues_mail_when_the_pane_refuses_typing_and_holds_no_draft(worker, monkeypatch):
    sent = []

    def deliver(to, body, sender, wake_it):
        sent.append(body)
        return tell_delivery.Delivery(worker, "", True, False, "listening")

    monkeypatch.setattr(tell_delivery, "deliver", deliver)
    monkeypatch.setattr(lemon.drafts, "of", lambda channel: "")
    _refusing_front_end(monkeypatch)

    assert lemon.say(CHANNEL, "while you work", Config()) == ""
    assert sent == ["while you work"]


def test_say_still_refuses_when_the_pane_holds_a_draft(worker, monkeypatch):
    monkeypatch.setattr(lemon.drafts, "of", lambda channel: "half a thought")
    _refusing_front_end(monkeypatch)

    assert lemon.say(CHANNEL, "hello", Config()) == "pane %1 doesn't show an empty prompt"


def test_say_keeps_an_openclaw_send_error_off_the_mail_fallback(monkeypatch):
    with db.connect() as conn:
        db.register_working(
            conn, "openclaw:agent:main:probe", "", name="probe", switch_source="openclaw-chat"
        )
    monkeypatch.setattr(
        lemon.openclaw_chat, "send_restoring", lambda *args, **_: "gateway timed out"
    )
    monkeypatch.setattr(lemon.drafts, "of", lambda channel: "")
    monkeypatch.setattr(lemon, "_mail", lambda *args: pytest.fail("queued mail after an error"))

    assert lemon.say("openclaw:agent:main:probe", "do it once", Config()) == "gateway timed out"


def test_say_refuses_empty_text(worker):
    assert lemon.say(CHANNEL, "  ", Config()) == "nothing to send"


def _attached(name: str, mime: str, raw: bytes) -> str:
    saved = attachments.save(name, mime, base64.b64encode(raw).decode())
    assert isinstance(saved, dict)
    return saved["id"]


def test_say_puts_attached_files_paths_into_a_typing_lemons_text(worker, monkeypatch):
    typed = []
    found = pick.named("tmux")
    assert found is not None
    prompt = lambda row, config, text: typed.append(text) or ""  # noqa: E731
    monkeypatch.setattr(
        lemon.pick,
        "named",
        lambda name: interface.FrontEnd(found.terminal, found.open_beside, None, prompt),
    )
    file_id = _attached("notes.txt", "text/plain", b"hi")

    assert lemon.say(CHANNEL, "", Config(), [file_id]) == ""
    [path] = attachments.found([file_id])  # type: ignore[misc]
    assert typed == [f"Attached file:\n- {path.path}"]


def test_say_gives_an_openclaw_session_the_folder_of_files_too_large_to_send(monkeypatch):
    sent = []

    def call(cli, method, params, timeout, by_cli=True):
        if "attachments" in params:
            raise lemon.gateway.TooLarge("too large")
        sent.append((params["sessionKey"], params["message"]))
        return {}

    monkeypatch.setattr(lemon.gateway, "call", call)
    with db.connect() as conn:
        db.register_working(
            conn, "openclaw:agent:main:probe", "", name="probe", switch_source="openclaw-chat"
        )
    ids = [_attached(name, "image/jpeg", b"jpg") for name in ("a.jpg", "b c.jpg")]

    assert lemon.say("openclaw:agent:main:probe", "look", Config(), ids) == ""

    [(key, text)] = sent
    assert key == "agent:main:probe" and text.startswith("look\n\nAttached files, in /")
    assert text.endswith(f":\n- {ids[0]}/a.jpg\n- {ids[1]}/b c.jpg")
    # the pattern OpenClaw finds an image's path in a message with
    assert not re.search(r"(?:^|\s|[\"'`(])(?:\.\.?/|[~/])[^\s\"'`()\[\]]*\.jpg", text)


def test_say_refuses_a_file_the_server_no_longer_has(worker):
    assert lemon.say(CHANNEL, "see this", Config(), ["20261126-120000-0123abcd"]) == (
        "an attachment is gone from the server; remove it and attach it again"
    )


def test_an_openclaw_lemon_takes_files_only_over_a_held_gateway_connection(monkeypatch):
    with db.connect() as conn:
        db.register_working(
            conn, "openclaw:agent:main:probe", "", name="probe", switch_source="openclaw-chat"
        )
    monkeypatch.setattr(lemon.gateway, "_held", None)
    assert lemon.view("openclaw:agent:main:probe", Config(), pr.no_state)["attach"] is False

    monkeypatch.setattr(lemon.gateway, "_held", object())
    assert lemon.view("openclaw:agent:main:probe", Config(), pr.no_state)["attach"] is True


def test_a_terminal_lemon_always_takes_files(worker, monkeypatch):
    monkeypatch.setattr(lemon.gateway, "_held", None)
    assert lemon.view(CHANNEL, Config(), pr.no_state)["attach"] is True


def _block(name, color, *channels, home=""):
    lemons = tuple(
        model.Lemon(c, 1, c, "", "", False, False, "", "", "", "", False, 0.0, "", "", False)
        for c in channels
    )
    return model.Block(name, "1", color, (model.Tree("k", "k", lemons, False),), home)


def test_a_lemons_group_is_its_blocks_unless_it_is_in_no_group():
    blocks = [
        _block("", "#c9b79c", "a"),
        _block("g", "#336699", "b"),
        _block("", "#aa5500", "c", home="h"),
    ]

    assert [lemon.group_of(blocks, c) for c in "abc?"] == [
        ("", ""),
        ("g", "#336699"),
        ("h", "#aa5500"),
        ("", ""),
    ]


def _in_group(channel):
    with db.connect() as conn:
        groups.store.add(conn, groups.store.create(conn, "g"), [channel])


def test_the_name_gets_the_color_with_whichever_text_contrasts_most(worker):
    _in_group(CHANNEL)

    inks = {
        c: lemon.view(CHANNEL, Config(), pr.no_state, group=("g", c))["ink"]
        for c in ("#f2d94e", "#223355", "#00aa00")
    }

    assert inks == {"#f2d94e": "#0b0e13", "#223355": "#f5f7fa", "#00aa00": "#0b0e13"}


def test_a_lemon_in_no_group_keeps_the_default_even_when_drawn_in_a_colored_block(worker):
    shown = lemon.view(CHANNEL, Config(), pr.no_state, group=("g", "#336699"))

    assert (shown["color"], shown["ink"]) == ("", "")


def test_a_lemon_in_a_group_by_its_briefs_lemon_id_gets_the_color(worker):
    with db.connect() as conn:
        lemon_id = identity.ensure(conn, worker)
        groups.store.add(conn, groups.store.create(conn, "g"), [lemon_id])

    assert lemon.view(CHANNEL, Config(), pr.no_state, group=("g", "#336699"))["color"] == "#336699"


def _unread(channel=CHANNEL):
    with db.connect() as conn:
        return db.get_by_channel(conn, channel, unread_only=False).is_unread


def test_a_lemon_is_marked_unread_by_hand_without_moving_its_age(worker):
    assert lemon.set_read(CHANNEL, True) == ""
    with db.connect() as conn:
        before = db.get_by_channel(conn, CHANNEL, unread_only=False).created_at

    assert lemon.set_read(CHANNEL, False) == ""

    assert _unread()
    with db.connect() as conn:
        assert db.get_by_channel(conn, CHANNEL, unread_only=False).created_at == before
    assert lemon.set_read(CHANNEL, True) == ""
    assert not _unread()


def test_marking_a_lemon_that_is_gone_says_so():
    assert "No live lemon" in lemon.set_read("claude:nope", True)


def test_the_page_is_told_when_its_lemon_is_marked_read_or_unread(worker):
    before = lemon.mark(CHANNEL)

    lemon.set_read(CHANNEL, False)
    unread = lemon.mark(CHANNEL)
    lemon.set_read(CHANNEL, True)

    assert len({before, unread, lemon.mark(CHANNEL)}) == 2


def test_a_lemon_whose_front_end_can_interrupt_gets_a_stop_button(worker):
    assert lemon.view(CHANNEL, Config(), pr.no_state)["stop"] is True


def test_stop_interrupts_through_the_front_end(worker, monkeypatch):
    stopped = []
    found = pick.named("tmux")
    assert found is not None
    monkeypatch.setattr(
        stops.pick,
        "named",
        lambda name: interface.FrontEnd(
            found.terminal,
            found.open_beside,
            None,
            None,
            interrupt=lambda row: stopped.append(row.channel) or "",
        ),
    )

    assert stops.stop(CHANNEL) == ""
    assert stopped == [CHANNEL]


def test_stop_says_why_where_the_front_end_cant_interrupt(worker, monkeypatch):
    found = pick.named("tmux")
    assert found is not None
    monkeypatch.setattr(
        stops.pick,
        "named",
        lambda name: interface.FrontEnd(found.terminal, found.open_beside, None, None),
    )

    assert stops.stop(CHANNEL) == "lemonaid can't stop a turn in this lemon's terminal"
    assert stops.stop("claude:gone") == "No live lemon on claude:gone"


def _archived_while_running(worker):
    with db.connect() as conn:
        identity.ensure(conn, worker)
        archive.archive(conn, worker, time.time(), {CHANNEL}, why="test")


def test_a_lemon_whose_brief_is_archived_is_still_typed_into(worker):
    _archived_while_running(worker)

    shown = lemon.view(CHANNEL, Config(), pr.no_state)

    assert (shown["how"], shown["unreachable"]) == ("tmux", "")


def test_a_mail_only_lemon_with_an_archived_brief_has_no_box(worker, monkeypatch):
    _archived_while_running(worker)
    monkeypatch.setattr(lemon.pick, "named", lambda name: None)

    assert lemon.view(CHANNEL, Config(), pr.no_state)["unreachable"]


def test_say_reports_both_refusals_when_neither_terminal_nor_mail_takes_it(worker, monkeypatch):
    _archived_while_running(worker)
    monkeypatch.setattr(lemon.drafts, "of", lambda channel: "")
    _refusing_front_end(monkeypatch)

    problem = lemon.say(CHANNEL, "hello", Config())

    assert problem.startswith("pane %1 doesn't show an empty prompt; and it can't be mailed")


def test_view_says_why_a_lemon_nothing_can_reach_has_no_box(monkeypatch):
    with db.connect() as conn:
        db.register_working(conn, "claude:lost", "", name="lost", switch_source="cmux")
    monkeypatch.setattr(lemon.pick, "named", lambda name: None)

    assert "claude:lost" in lemon.view("claude:lost", Config(), pr.no_state)["unreachable"]


def test_view_says_a_lemon_whose_openclaw_agent_was_removed_has_no_box():
    with db.connect() as conn:
        db.register_working(conn, "openclaw:agent:garden:main", "", name="garden")
        conn.execute(
            "UPDATE notifications SET metadata = json_set(metadata, '$.unreachable', 'Its OpenClaw agent was removed')"
        )
        conn.commit()

    assert (
        "agent was removed"
        in lemon.view("openclaw:agent:garden:main", Config(), pr.no_state)["unreachable"]
    )
