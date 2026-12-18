"""What a brief shows first: who, its status, and what it needs from Sam."""

import dataclasses
from pathlib import Path

import pytest

from lemonaid.brief import render, target

_WHERE = {"tmux_session": "work", "directory": "~/work", "branch": "feat/x"}
_AUTHOR = target.Identity(name="author", backend="Claude", model="Opus", tmux_window="2", **_WHERE)
_REVIEWER = target.Identity(name="reviewer", backend="Codex", tmux_window="4", **_WHERE)


def _brief(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / f"{name}.md"
    path.write_text(text)
    return path


def _no_prs(ref: str, cwd: Path | None) -> str:
    return ""


def test_needs_you_comes_right_after_identity_and_status_whatever_the_order(tmp_path):
    path = _brief(
        tmp_path,
        "task",
        "# Task\n\nStatus: blocked\n\n## Now\n- Done: a lot\n- Next: more\n"
        "- Waiting on: nothing\n- Needs you: say yes\n",
    )

    out = render.markdown(target.Target([path], [], None, [], "", lemon=_AUTHOR), 0, _no_prs)

    assert out.startswith(
        "### author · Claude / Opus · work:2\n\n**Task**  \n**Status:** blocked\n\n"
    )
    assert "> **Needs you:** say yes" in out
    assert out.index("**Task**") < out.index("Needs you") < out.index("**Next:**")
    assert out.index("**Next:** more") < out.index("**Done:** a lot")
    assert "Waiting on" not in out


def test_brief_show_includes_the_results_summary(tmp_path):
    path = _brief(
        tmp_path,
        "task",
        "# Task\n\nStatus: done\n\n## Now\n- Done: shipped\n\n"
        "## Executive Summary of Results\n\nThe feature shipped.\n",
    )

    out = render.markdown(target.Target([path], [], None, [], "", lemon=_AUTHOR), 0, _no_prs)

    assert "**Executive Summary of Results:** The feature shipped." in out


@pytest.mark.parametrize(
    ("status", "summary", "shown"),
    [
        ("merge", "Shipped it.", "**Executive Summary of Results:** Shipped it."),
        ("blocked", "Leave this blank.", "▸ Executive Summary of Results\n"),
        ("blocked", "x" * 400, "▸ Executive Summary of Results (400 characters)"),
    ],
)
def test_the_results_summary_is_expanded_for_some_statuses_and_collapsed_for_the_rest(
    tmp_path, status, summary, shown
):
    path = _brief(
        tmp_path,
        "task",
        f"# Task\n\nStatus: {status}\n\n## Now\n- Done: x\n\n"
        f"## Executive Summary of Results\n\n{summary}\n",
    )

    out = render.markdown(target.Target([path], [], None, [], "", lemon=_AUTHOR), 0, _no_prs)

    assert shown in out
    assert (summary in out) == (status == "merge")


def test_sub_headings_render_like_bullets(tmp_path):
    path = _brief(
        tmp_path,
        "task",
        "# Task\n\nStatus: blocked\n\n## Now\n### Done\n- a\n\n### Needs you\n- one\n- two\n",
    )

    out = render.markdown(target.Target([path], [], None, [], "", lemon=_AUTHOR), 0, _no_prs)

    assert "> **Needs you:**\n>\n> - one\n> - two" in out
    assert out.index("> - two") < out.index("**Done:**")


def test_pr_state_follows_the_status(tmp_path):
    path = _brief(tmp_path, "task", "# Task\n\nStatus: running\n\n## Now\n- Waiting on: PR #74\n")
    asked: list[tuple[str, Path | None]] = []

    def pr_state(ref: str, cwd: Path | None) -> str:
        asked.append((ref, cwd))
        return "merged"

    out = render.markdown(target.Target([path], [], None, [], "", lemon=_AUTHOR), 0, pr_state)

    assert "**Status:** running · **PR:** #74 merged" in out
    assert asked == [("74", tmp_path)]


def test_a_session_shows_window_two_in_full_and_the_rest_compact(tmp_path):
    author = _brief(tmp_path, "a", "# Build\n\nStatus: working\n\n## Now\n- Next: tests\n")
    reviewer = _brief(
        tmp_path,
        "r",
        "# Review\n\nStatus: waiting\n\n## Now\n- Done: pass one\n- Next: pass two\n"
        "- Waiting on:\n  - fixes\n  - CI\n- Needs you: a ruling\n",
    )
    found = target.Target(
        [reviewer, author],
        [],
        None,
        [],
        "work",
        "# work · 2 lemons",
        identities={author: _AUTHOR, reviewer: _REVIEWER},
    )

    out = render.markdown(found, 0, _no_prs)

    assert out.startswith("# work · 2 lemons\n\n---\n\n### w2 · author · Claude / Opus")
    reviewer_part = out[out.index("### w4 · reviewer · Codex") :]
    assert "> **Needs you:** a ruling" in reviewer_part
    assert "**Waiting on:** fixes (+1 more)" in reviewer_part
    assert "pass one" not in out and "pass two" not in out
    assert "**Next:** tests" in out
    assert out.count("~/work · feat/x") == 1


def test_a_lemon_id_and_parent_follow_the_title_on_one_line_in_a_compact_section(tmp_path):
    author = _brief(
        tmp_path, "a", "# Build (v2)\n\nLemon-ID: build.QuickOdd\n\nStatus: working\n\n## Now\n"
    )
    reviewer = _brief(
        tmp_path, "r", "# Review\n\nLemon-ID: review.SaltyEbb\n\nStatus: waiting\n\n## Now\n"
    )
    found = target.Target(
        [reviewer, author],
        [],
        None,
        [],
        "work",
        "# work · 2 lemons",
        identities={author: _AUTHOR, reviewer: _REVIEWER},
    )
    shown = render.view(found, 0, _no_prs)
    shown = dataclasses.replace(
        shown,
        sections=tuple(
            dataclasses.replace(s, parent="hq.BlessBar", parent_name="lemonaid HQ")
            for s in shown.sections
        ),
    )

    out = render.to_markdown(shown, 0)

    assert (
        "### w2 · author · Claude / Opus\n\n**Build (v2)**  \nBrief-ID: `build`.**QuickOdd**  \n"
        "Parent: lemonaid HQ (`hq`.**BlessBar**)  \n**Status:** no Status: active or idle"
    ) in out
    assert (
        "**Review**  \nBrief-ID: `review`.**SaltyEbb** · Parent: lemonaid HQ (`hq`.**BlessBar**)  \n"
        "**Status:** no Status: active or idle"
    ) in out


def test_every_lemon_in_a_session_gets_a_section_with_its_own_brief_or_none(tmp_path):
    author = _brief(tmp_path, "a", "# Build\n\nStatus: working\n\n## Now\n- Next: tests\n")
    notes = tmp_path / "place" / ".z"
    notes.mkdir(parents=True)
    (notes / "brief-codex.md").write_text(
        "# Review\n\nStatus: waiting\n\n## Now\n- Waiting on: CI\n"
    )
    place = tmp_path / "place"
    third = target.Identity(name="helper", backend="Claude", tmux_window="5", **_WHERE)
    found = target.Target(
        [author],
        [place],
        place,
        ["work"],
        "work",
        "# work · 3 lemons",
        members=[
            target.Target([], [place], place, ["codex"], "r", lemon=_REVIEWER),
            target.Target([author], [place], place, ["claude"], "a", lemon=_AUTHOR),
            target.Target([], [place], place, ["helper"], "h", lemon=third),
        ],
    )

    shown = render.view(found, 0, _no_prs)
    out = render.to_markdown(shown, 0)

    assert [s.lemon.name for s in shown.sections] == ["author", "reviewer", "helper"]
    assert [s.title for s in shown.sections] == ["Build", "Review", ""]
    assert out.index("### w4 · reviewer") < out.index("**Waiting on:** CI") < out.index("### w5")
    assert out.endswith("updated just now*") and out.count("updated") == 2
    assert shown.sections[2].body == "No brief is attached, and none in `.z/` is named for it."


def test_a_brief_named_for_the_session_is_shown_for_one_lemon_only(tmp_path):
    place = tmp_path / "place"
    (place / ".z").mkdir(parents=True)
    (place / ".z" / "brief-work.md").write_text("# Shared\n\nStatus: working\n")
    found = target.Target(
        [],
        [place],
        place,
        ["work"],
        "work",
        "# work · 2 lemons",
        members=[
            target.Target([], [place], place, ["codex", "work"], "r", lemon=_REVIEWER),
            target.Target([], [place], place, ["claude", "work"], "a", lemon=_AUTHOR),
        ],
    )

    shown = render.view(found, 0, _no_prs)

    assert [s.path for s in shown.sections] == [place / ".z" / "brief-work.md", None]
    assert shown.sections[1].body == (
        "No brief is attached; the one in `.z/` is shown for another lemon above."
    )


def test_running_shows_before_waiting_on_in_full_and_compact(tmp_path):
    text = (
        "# Task\n\nStatus: running\n\n## Now\n- Waiting on: CI\n"
        "- Running:\n  - UA run in work:3\n  - console in work:5\n"
    )
    author = _brief(tmp_path, "a", text)
    reviewer = _brief(tmp_path, "r", text)
    found = target.Target(
        [reviewer, author],
        [],
        None,
        [],
        "work",
        "# work · 2 lemons",
        identities={author: _AUTHOR, reviewer: _REVIEWER},
    )

    out = render.markdown(found, 0, _no_prs)

    author_part, reviewer_part = out.split("### w4 · reviewer · Codex")
    assert author_part.index("**Running:**\n\n- UA run") < author_part.index("**Waiting on:** CI")
    assert "**Running:** UA run in work:3 (+1 more)" in reviewer_part


def test_a_lone_lemon_with_no_brief_still_shows_who_and_where_it_is(tmp_path):
    place = tmp_path / "place"
    shown = render.view(target.Target([], [place], place, ["work"], "", lemon=_AUTHOR), 0, _no_prs)
    out = render.to_markdown(shown, 0)

    assert [(s.lemon, s.path) for s in shown.sections] == [(_AUTHOR, None)]
    assert out.startswith("### author · Claude / Opus · work:2\n\n**Status:** no brief")
    assert "says where this work stands" in out
    assert "~/work · feat/x" in out


def test_a_lone_lemon_with_no_brief_keeps_its_saved_work_status(tmp_path):
    place = tmp_path / "place"
    (place / ".z").mkdir(parents=True)
    (place / ".z" / "state.md").write_text("Paused at the parser rewrite.\n")
    shown = render.view(target.Target([], [place], place, ["work"], "", lemon=_AUTHOR), 0, _no_prs)

    assert "Paused at the parser rewrite." in render.to_markdown(shown, 0)


def test_a_brief_shows_without_its_html_comments(tmp_path):
    path = _brief(
        tmp_path,
        "task",
        "# Task\n\n## Now\n\n- <wbr><!--[marj:k7q] wbr-->first<!--[/marj:k7q]--> step\n\n"
        '<!-- [marj:threads]\n{"id": "k7q", "body": "see https://github.com/o/r/pull/9"}\n-->\n',
    )

    out = render.markdown(target.Target([path], [], None, [], "", lemon=_AUTHOR), 0, _no_prs)

    assert "first step" in out
    assert "marj" not in out and "wbr" not in out


def test_an_html_comment_opener_in_a_code_span_hides_nothing(tmp_path):
    path = _brief(
        tmp_path,
        "task",
        "# Task\n\n## Now\n\nmarj starts a comment with `<!--`.\n\n## Limits\n\n- stay small\n\n"
        '<!-- [marj:threads]\n{"id": "k7q", "body": "why?"}\n-->\n',
    )

    out = render.markdown(target.Target([path], [], None, [], "", lemon=_AUTHOR), 0, _no_prs)

    assert "`<!--`" in out and "stay small" in out
    assert "why?" not in out
