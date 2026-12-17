from lemonaid_slack import events

HOST = "acme.slack.com"
POST = "1794857990.000002"
REPLY = "1794857995.000003"


def _message(**more) -> dict:
    return {"type": "message", "channel": "C0TEAM", "ts": POST, "user": "U0ANN", **more}


def test_a_post_and_a_reply_are_told_apart_and_linked():
    post = events.record(_message(text="hi"), HOST)
    reply = events.record(_message(ts=REPLY, thread_ts=POST), HOST)
    broadcast = events.record(_message(ts=REPLY, thread_ts=POST, subtype="thread_broadcast"), HOST)

    assert (
        post["type"] == "message"
        and post["link"] == f"https://{HOST}/archives/C0TEAM/p1794857990000002"
    )
    assert reply["type"] == broadcast["type"] == "reply"
    assert reply["thread_ts"] == POST and "thread_ts=" in reply["link"]


def test_a_root_whose_thread_ts_is_its_own_is_a_post():
    assert events.record(_message(thread_ts=POST), HOST)["type"] == "message"


def test_edits_and_deletions_name_the_message_they_change():
    edited = events.record(
        _message(
            subtype="message_changed", ts="1794857999.000001", message={"ts": POST, "text": "new"}
        ),
        HOST,
    )
    deleted = events.record(
        _message(subtype="message_deleted", deleted_ts=POST, previous_message={"ts": POST}), HOST
    )

    assert (edited["type"], edited["ts"], edited["text"]) == ("message_changed", POST, "new")
    assert (deleted["type"], deleted["ts"]) == ("message_deleted", POST)


def test_a_reaction_names_the_message_and_who_reacted():
    found = events.record(
        {
            "type": "reaction_added",
            "user": "U0SAM",
            "reaction": "eyes",
            "item_user": "U0ANN",
            "item": {"type": "message", "channel": "C0TEAM", "ts": REPLY},
            "event_ts": "1794858000.000001",
        },
        HOST,
    )

    assert found["channel"] == "C0TEAM" and found["ts"] == REPLY
    assert (found["user"], found["reaction"], found["item_user"]) == ("U0SAM", "eyes", "U0ANN")


def test_noise_carries_no_record():
    file_reaction = {"type": "reaction_added", "item": {"type": "file", "file": "F1"}}
    for event in (
        _message(subtype="message_replied"),
        _message(subtype="channel_join"),
        {"type": "user_typing", "channel": "C0TEAM"},
        file_reaction,
    ):
        assert events.record(event, HOST) is None


def test_a_gap_is_chosen_whatever_the_kinds():
    assert events.chosen(events.gap("down"), ["reaction_added"])
    assert not events.chosen({"type": "reply"}, ["message"])
