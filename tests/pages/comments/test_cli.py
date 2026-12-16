import argparse
import json

import pytest

from lemonaid.pages import cli, named
from lemonaid.pages.comments import log, threads

from .shared import ANCHOR, page


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    brief = tmp_path / "briefs" / "brief-a.md"
    brief.parent.mkdir(exist_ok=True)
    brief.write_text("---\ntype: Brief\nbrief-id: PineCone.form\n---\n# Form\n")
    monkeypatch.setattr(named, "brief", lambda args: (brief, ""))
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers())

    def run(*words):
        args = parser.parse_args(["page", *words, "--self"])
        args.func(args)
        return capsys.readouterr().out

    return run


def test_a_lemon_reads_answers_resolves_and_reopens(run, tmp_path):
    on = page(tmp_path)
    thread = log.add(on, "Ada", "why?", file="index.html", anchor=ANCHOR)[0]["id"]

    assert "brown fox" in run("comments", "form") and "waiting on you" in run("comments", "form")
    run("reply", "form", thread, "because", "--resolve")
    answer = log.read(on)[1]
    assert (answer["author"], answer["by"], answer["body"]) == ("PineCone", "lemon", "because")
    assert run("comments", "form").strip() == "" and "why?" in run("comments", "form", "--all")
    run("reopen", "form", thread)
    assert not threads.of(log.read(on))[0].resolved
    found = json.loads(run("comments", "form", thread, "--json"))["threads"]
    assert [t["id"] for t in found] == [thread]


def test_a_thread_that_isnt_there_is_an_error(run, tmp_path):
    page(tmp_path)
    for words in (
        ("reply", "form", "zzz", "x"),
        ("resolve", "form", "zzz"),
        ("comments", "form", "zzz"),
    ):
        with pytest.raises(SystemExit):
            run(*words)
