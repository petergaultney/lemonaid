from lemonaid.doc_plugins import protocol


def test_records_follow_their_thread_line_and_text_lines_join():
    reading = protocol.parse(
        "thread a\nlast Sam\nwaiting\ngist Sam: hi\ntext Sam:\ntext hi\ntext \ntext there\n"
        "thread b\nlast Mo\ntext Mo: ok\n"
    )

    assert reading == protocol.Reading(
        (
            protocol.Thread("a", "Sam", True, "Sam:\nhi\n\nthere", "Sam: hi"),
            protocol.Thread("b", "Mo", False, "Mo: ok", "Mo: ok"),
        ),
        (),
        True,
    )


def test_notes_and_incomplete_describe_the_whole_reading():
    reading = protocol.parse("note answer with x\nthread a\nwaiting\nincomplete\nnote and y\n")

    assert reading.notes == ("answer with x", "and y")
    assert not reading.complete
    assert [t.key for t in reading.threads] == ["a"]


def test_unknown_fields_and_fields_before_any_thread_are_skipped():
    reading = protocol.parse("version 2\nlast nobody\nthread a\ncolour red\ntext hi\n")

    assert reading.threads == (protocol.Thread("a", "", False, "hi", "hi"),)


def test_a_missing_gist_is_the_text_on_one_line_cut_to_100_characters():
    [thread] = protocol.parse("thread a\ntext one\ntext " + "x" * 200 + "\n").threads

    assert thread.gist == ("one " + "x" * 200)[:100]


def test_a_thread_can_give_its_passage_its_comments_and_whether_it_is_resolved():
    [thread] = protocol.parse(
        "thread a\nspan 4 9\ntext Ada: why?\ncomment Ada\nat 2026-12-17T20:00:00Z\nbody why?\n"
        "body really\ncomment Mo (Author)\nlemon\nbody because\nlast Mo (Author)\nresolved\n"
    ).threads

    assert thread.span == (4, 9)
    assert thread.comments == (
        protocol.Said("Ada", "2026-12-17T20:00:00Z", False, "why?\nreally"),
        protocol.Said("Mo (Author)", "", True, "because"),
    )
    assert thread.last == "Mo (Author)"  # a thread's own field after a comment stays the thread's
    assert thread.resolved
    assert thread.text == "Ada: why?"


def test_a_span_that_isnt_two_ordered_numbers_is_no_span():
    found = protocol.parse("thread a\nspan 9 4\nthread b\nspan x 4\nthread c\nspan 4\n").threads

    assert [t.span for t in found] == [None, None, None]
