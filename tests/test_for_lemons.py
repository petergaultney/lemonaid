"""`lemonaid for-lemons` has to work from an installed copy, not only a checkout.

An agent reaches lemonaid through the CLI and has no reason to know where a
markdown file lives on disk, so the guide has to be reachable by command.
"""

import argparse

import pytest

from lemonaid import for_lemons, for_lemons_topics


def _run(*argv: str) -> None:
    parser = argparse.ArgumentParser()
    for_lemons.setup_parser(parser.add_subparsers())
    args = parser.parse_args(["for-lemons", *argv])
    args.func(args)


def test_the_guide_is_findable():
    """Either installed beside the package or in a checkout - one of them must hit."""
    assert for_lemons.guide_path() is not None


def test_the_guide_is_the_one_humans_read():
    path = for_lemons.guide_path()

    assert path is not None
    assert path.name == "for-lemons.md"
    assert "Places" in path.read_text()


def test_all_prints_the_contents(capsys):
    _run("--all")

    assert "Lemonaid for Lemons" in capsys.readouterr().out


def test_path_prints_a_location_instead(capsys):
    _run("--path")

    printed = capsys.readouterr().out.strip()
    assert printed.endswith("for-lemons.md")
    assert "Lemonaid for Lemons" not in printed


def test_a_missing_guide_says_where_to_find_it(monkeypatch, capsys):
    monkeypatch.setattr(for_lemons, "guide_path", lambda _: None)

    with pytest.raises(SystemExit):
        _run()

    assert "docs/for-lemons.md" in capsys.readouterr().err


def test_the_guide_covers_every_place_verb():
    """A verb an agent can call but can't read about is the gap this command closes."""
    text = for_lemons.guide_path().read_text()

    for verb in ("place open", "place list", "place toss", "place hooks"):
        assert verb in text


def test_the_guide_does_not_say_json_implies_yes():
    path = for_lemons.guide_path()

    assert path is not None
    assert "`--json` implies `--yes`" not in path.read_text()


def test_the_index_names_every_topic_in_under_60_lines(capsys):
    _run()

    out = capsys.readouterr().out
    assert len(out.splitlines()) < 60
    assert "for-lemons --all" in out
    for topic in for_lemons_topics.TOPICS:
        assert f"\n  {topic.name} " in out
        assert topic.when in out


def test_every_section_belongs_to_one_topic():
    """A new section of the guide needs a topic, or the index never leads to it."""
    path = for_lemons.guide_path()
    assert path is not None

    in_guide = [section.title for section in for_lemons_topics.sections(path.read_text())]
    in_topics = [title for topic in for_lemons_topics.TOPICS for title in topic.sections]
    assert sorted(in_topics) == sorted(in_guide)


def test_topic_names_are_unique():
    names = [topic.name for topic in for_lemons_topics.TOPICS]

    assert len(names) == len(set(names))


def test_a_topic_prints_only_its_sections(capsys):
    _run("graft")

    out = capsys.readouterr().out
    assert out.startswith("### Putting a lemon on another's tree\n")
    assert "--onto SillyOil" in out
    assert "Gardening" not in out


def test_a_heading_in_a_fenced_example_starts_no_section(capsys):
    _run("status")

    out = capsys.readouterr().out
    assert "\n## Questions\n" in out
    assert "`brief status` takes only the state" in out


def test_an_unknown_topic_fails_with_the_topics(capsys):
    with pytest.raises(SystemExit) as exited:
        _run("tree")

    assert exited.value.code == 1
    printed = capsys.readouterr()
    assert printed.out == ""
    assert "No topic 'tree'" in printed.err
    for topic in for_lemons_topics.TOPICS:
        assert topic.name in printed.err
