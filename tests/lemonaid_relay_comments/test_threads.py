import time

from lemonaid_relay_comments import threads

_ASKED = '{==the claim==}{{authorId="1" author="Sam Rivera">>is this true?<<}}'
_ANSWERED = _ASKED + '{{authorId="s" author="MotorHoe (Author)">>Yes.<<}}'


def test_a_thread_is_unanswered_until_its_last_block_is_mine():
    text = f"Intro.\n\n{_ASKED}\n\nMiddle.\n\n{_ANSWERED}\n"

    assert threads.unanswered(text, {"MotorHoe (Author)"}) == [_ASKED]


def test_a_legacy_name_counts_as_mine():
    thread = _ASKED + '{{author="Claude">>Checked.<<}}'

    assert threads.unanswered(thread, {"MotorHoe (Author)", "Claude"}) == []


def test_author_falls_back_to_author_id_and_attributes_may_come_in_any_order():
    assert threads.unanswered('{{authorId="Claude">>note<<}}', {"Claude"}) == []
    assert (
        threads.unanswered('{{author="Claude" authorId="sess" extra="x">>note<<}}', {"Claude"})
        == []
    )


def test_a_gap_between_blocks_splits_the_thread():
    text = '{{author="Sam">>one<<}} {{author="Claude">>two<<}}'

    assert threads.unanswered(text, {"Claude"}) == ['{{author="Sam">>one<<}}']


def test_the_body_keeps_highlighted_text_and_drops_blocks():
    assert threads.body_without_threads(f"A {_ANSWERED} B") == "A the claim B"


def test_the_gist_names_the_last_author_and_flattens_newlines():
    assert threads.gist('{{author="Sam">>line one\nline two<<}}') == ("Sam: line one line two")


def test_thread_text_keeps_line_breaks_and_the_whole_comment():
    body = "line one\nline two " + "x" * 3000

    assert threads.full_text(f'{{{{author="Sam">>{body}<<}}}}') == f"Sam:\n{body}"


def test_thread_text_is_cut_with_a_pointer_to_the_source():
    text = threads.full_text('{{author="Sam">>' + "x" * 5000 + "<<}}")

    assert "1000 characters omitted; read the source" in text


def test_a_thread_key_is_unchanged_from_before_relay_was_a_plugin():
    """sha1 of the layout-normalized thread, so a waiter's saved cursors still match."""
    assert threads.key(_ASKED) == "fe6a945ce8d38e28"
    assert threads.key(_ASKED.replace(" ", "  ")) == threads.key(_ASKED)


def _passage(text: str) -> str:
    return threads.passages(text)[-1][1]


def test_a_highlight_is_quoted_with_its_line_and_heading_and_kept_multiline():
    text = "# Top\n\n## Facts\n\n| a | b |\n|---|---|\n" + _ASKED.replace(
        "the claim", "| 1 | 2 |\n| 3 | 4 |"
    )

    assert _passage(text) == (
        "Highlighted text (line 7, under ## Facts):\n> | 1 | 2 |\n> | 3 | 4 |\n"
    )


def test_a_thread_without_a_highlight_shows_its_line_without_comment_blocks():
    text = 'Intro\n\nThe sky is blue. {{author="Sam">>why?<<}} Really.\n'

    assert _passage(text) == (
        "Line the comment is attached to (line 3):\n> The sky is blue.  Really.\n"
    )


def test_a_comment_on_its_own_line_falls_back_to_the_line_above():
    text = 'Intro text\n{{author="Sam">>why?<<}}\n'

    assert _passage(text).startswith("Line the comment is attached to (line 2):\n> Intro text")


def test_a_lone_comment_has_no_passage_and_headings_in_code_fences_are_ignored():
    assert _passage('{{author="Sam">>hi<<}}') == ""
    assert "under" not in _passage("```\n# not a heading\n```\n" + _ASKED)


def test_a_long_passage_is_cut_but_the_comment_is_whole():
    thread = "{==" + "y" * 2000 + '==}{{author="Sam">>' + "x" * 3000 + "<<}}"
    text = threads.full_text(thread, _passage(thread))

    assert "500 characters omitted" in text
    assert text.endswith("Sam:\n" + "x" * 3000)


def test_a_reply_still_shows_the_highlight():
    assert "> the claim" in _passage(f"A\n{_ANSWERED}")


def test_a_code_example_inside_a_longer_fence_does_not_become_the_heading():
    text = "# Real\n\n````md\n```py\n# Example\n```\n````\n\n" + _ASKED

    assert "under # Real)" in _passage(text)


def test_a_comment_heavy_document_is_scanned_once():
    """Rescanning the document per thread took 13 s at 2000 threads; a plugin call is cut off at 10 s."""
    text = "".join('Line {==w==}{{author="Sam">>q<<}}\n' for _ in range(5000))
    started = time.monotonic()

    assert len(threads.passages(text)) == 5000
    assert time.monotonic() - started < 3


def test_a_long_run_of_standalone_comments_is_scanned_once():
    text = "Intro\n" + '{{author="Sam">>q<<}}\n' * 20000
    started = time.monotonic()

    assert len(threads.passages(text)) == 20000
    assert time.monotonic() - started < 3


def test_an_example_block_inside_code_is_not_a_thread():
    text = (
        'Write `{{authorId="x" author="Filmy Boy (Author)">>text<<}}` to reply.\n\n'
        '```\n{{author="Sam">>fenced<<}}\n```\n\n'
        f"{_ASKED}\n"
    )

    assert threads.threads(text) == [_ASKED]
    assert threads.body_without_threads(text) == text.replace(_ASKED, "the claim")


def test_a_block_carrying_one_of_my_ids_is_mine_whatever_its_name():
    thread = _ASKED + '{{authorId="FilmyBoy.plan" author="Filmy Boy (Author)">>Done.<<}}'

    assert threads.unanswered(thread, {"QuickOdd (Author)", "FilmyBoy.plan"}) == []


def test_a_fence_inside_a_comment_hides_no_later_thread():
    fenced = '{{authorId="FilmyBoy.plan" author="Filmy Boy (Author)">>Run:\n```\nmake\n```<<}}'
    text = f"{fenced}\n\nLater.\n\n{_ASKED}\n"

    assert threads.threads(text) == [fenced, _ASKED]


def test_a_longer_closing_fence_ends_the_code():
    text = '````\n{{author="Sam">>fenced<<}}\n`````\n\n' + _ASKED

    assert threads.threads(text) == [_ASKED]
