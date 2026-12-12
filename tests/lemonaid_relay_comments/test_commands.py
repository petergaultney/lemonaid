"""`lemonaid relay-comments reply|comment`, signed through a stand-in for lemonaid."""

import io
import sys
from pathlib import Path

import pytest

from lemonaid_relay_comments import commands, threads

_THREAD = '{==the claim==}{{authorId="7" author="Sam Rivera">>is this true?<<}}'


@pytest.fixture
def doc(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv(
        "LEMONAID", f"{sys.executable} {Path(__file__).with_name('fake_lemonaid.py')}"
    )
    monkeypatch.delenv("FAKE_BRIEF_ID", raising=False)
    monkeypatch.delenv("FAKE_CHANNEL", raising=False)
    monkeypatch.delenv("FAKE_SIGNATURE", raising=False)
    path = tmp_path / "plan.md"
    path.write_text(f"# Plan\n\nIntro {_THREAD} and the rest.\n")
    return path


def _run(monkeypatch, text: str, *argv: str) -> int:
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    return commands.run(argv)


def test_a_reply_is_signed_with_the_callers_brief(doc, monkeypatch):
    monkeypatch.setenv("FAKE_BRIEF_ID", "FilmyBoy.plan")

    assert _run(monkeypatch, "Yes.\n", "reply", str(doc), threads.key(_THREAD)) == 0
    assert doc.read_text() == (
        f'# Plan\n\nIntro {_THREAD}{{{{authorId="FilmyBoy.plan" author="Filmy Boy (Author)">>Yes.<<}}}}'
        " and the rest.\n"
    )


def test_a_lemon_without_a_brief_signs_with_its_harness(doc, monkeypatch):
    monkeypatch.setenv("FAKE_CHANNEL", "codex:abc")

    assert _run(monkeypatch, "Yes.", "reply", str(doc), threads.key(_THREAD)) == 0
    assert '{{authorId="codex:abc" author="Codex">>Yes.<<}}' in doc.read_text()


def test_a_caller_lemonaid_cannot_identify_is_refused(doc, monkeypatch, capsys):
    before = doc.read_text()

    assert _run(monkeypatch, "Yes.", "reply", str(doc), threads.key(_THREAD)) == 1
    assert doc.read_text() == before
    assert "can't tell which lemon you are" in capsys.readouterr().err


def test_a_stale_key_is_refused_and_lists_the_threads_now(doc, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_BRIEF_ID", "FilmyBoy.plan")

    assert _run(monkeypatch, "Yes.", "reply", str(doc), "0000") == 1
    assert threads.key(_THREAD) in capsys.readouterr().err


def test_a_comment_highlights_text_that_occurs_once(doc, monkeypatch):
    monkeypatch.setenv("FAKE_BRIEF_ID", "FilmyBoy.plan")

    assert (
        _run(monkeypatch, "Why?", "comment", str(doc), "--on", "the rest", "--role", "Reviewer")
        == 0
    )
    assert doc.read_text().endswith(
        ' and {==the rest==}{{authorId="FilmyBoy.plan" author="Filmy Boy (Reviewer)">>Why?<<}}.\n'
    )


def test_a_comment_on_text_inside_a_thread_or_repeated_is_refused(doc, monkeypatch):
    monkeypatch.setenv("FAKE_BRIEF_ID", "FilmyBoy.plan")

    assert _run(monkeypatch, "Why?", "comment", str(doc), "--on", "the claim") == 1
    assert _run(monkeypatch, "Why?", "comment", str(doc), "--on", "e") == 1


def test_the_name_comes_from_the_brief_id_whatever_the_docs_signature_says(doc, monkeypatch):
    monkeypatch.setenv("FAKE_BRIEF_ID", "FilmyBoy.plan")
    monkeypatch.setenv("FAKE_SIGNATURE", "Sam Rivera (Reviewer)")

    assert _run(monkeypatch, "Yes.", "reply", str(doc), threads.key(_THREAD)) == 0
    assert 'author="Filmy Boy (Reviewer)"' in doc.read_text()
    assert "Sam Rivera (Reviewer)" not in doc.read_text()


def test_a_role_that_is_not_one_is_refused(doc, monkeypatch):
    monkeypatch.setenv("FAKE_BRIEF_ID", "FilmyBoy.plan")

    assert (
        _run(monkeypatch, "Yes.", "reply", str(doc), threads.key(_THREAD), "--role", "Owner") == 1
    )


@pytest.mark.parametrize("signature", ["FilmyBoy (Reviewer)", "Reviewer (FilmyBoy)"])
def test_the_role_is_read_from_either_signature_order(doc, monkeypatch, signature):
    monkeypatch.setenv("FAKE_BRIEF_ID", "FilmyBoy.plan")
    monkeypatch.setenv("FAKE_SIGNATURE", signature)

    assert _run(monkeypatch, "Yes.", "reply", str(doc), threads.key(_THREAD)) == 0
    assert 'author="Filmy Boy (Reviewer)"' in doc.read_text()
