from pathlib import Path

import pytest

from lemonaid.docs import triggers
from lemonaid.docs.frontmatter import Trigger


@pytest.mark.parametrize(
    "command",
    [
        "gh pr create --draft",
        "cd ~/src/app && gh pr create",
        "GH_HOST=example.com gh pr create",
        "git push -u origin topic; gh pr create --fill",
        "echo start\ngh pr create",
    ],
)
def test_a_command_regex_matches_each_simple_command(command):
    assert triggers.matches(
        Trigger("command", r"^gh pr create\b"), triggers.Action(commands=(command,))
    )


def test_a_command_regex_does_not_match_inside_another_command():
    action = triggers.Action(commands=("echo 'gh pr create'",))

    assert not triggers.matches(Trigger("command", r"^gh pr create\b"), action)


@pytest.mark.parametrize(
    ("pattern", "command"),
    [
        # The shadow log's cases: a script piped in that only mentions the words.
        (r"build_push\.py", "python3 - notes.md <<'EOF'\nprint('run build_push.py')\nEOF"),
        (r"\bduckdb\b", 'python3 - <<"EOF"\nimport duckdb\nEOF'),
        (r"^git commit", "cat > msg.txt <<EOF\ngit commit -m x\nEOF"),
        (r"^git commit", "cat <<-EOF\n\tgit commit -m x\n\tEOF"),
        (r"^gh pr create", "cat <<A <<'B'\none\nA\ngh pr create\nB"),
        (r"^gh pr create", "cat <<EOF\nnever closed\ngh pr create"),
    ],
)
def test_a_command_regex_does_not_match_inside_a_heredoc(pattern, command):
    action = triggers.Action(commands=(command,))

    assert not triggers.matches(Trigger("command", pattern), action)


@pytest.mark.parametrize(
    ("pattern", "command"),
    [
        (r"^python3? -\s*<<", "python3 - <<'EOF'\nprint(1)\nEOF"),
        (r"^gh pr create", "cat > body.md <<'EOF' && gh pr create\ntext\nEOF"),
        (r"^gh pr create", "cat > body.md <<'EOF'\ntext\nEOF\ngh pr create"),
        (r"^gh pr create", "cat <<-EOF\n\ttext\n\tEOF\ngh pr create"),
        (r"^gh pr create", "cat <<A <<B\none\nA\ntwo\nB\ngh pr create"),
        (r"^gh pr create", "cat <<< 'here string'\ngh pr create"),
    ],
)
def test_a_command_regex_matches_around_a_heredoc(pattern, command):
    action = triggers.Action(commands=(command,))

    assert triggers.matches(Trigger("command", pattern), action)


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m 'fix; gh pr create'",
        'git commit -m "fix && gh pr create"',
        'git commit -m "say \\"hi\\"; gh pr create"',
        "git commit -m 'subject\n\ngh pr create'",
    ],
)
def test_a_quoted_separator_does_not_split(command):
    action = triggers.Action(commands=(command,))

    assert not triggers.matches(Trigger("command", r"^gh pr create\b"), action)


@pytest.mark.parametrize(
    "command",
    [
        "((1<<1))\necho MARK",
        ": <<$'A'\nA\necho MARK",
        ": x\\ #; echo MARK",
        "cat <<A\n$(\necho MARK\n)\nA",
        'echo "$(case x in x)\necho MARK\nesac)"',
        'echo "`\necho MARK\n`"',
        "case x in (x) echo MARK;; esac",
        "cat <<EOF\n$\\\n(echo MARK)\nEOF",
        "cat <<$'\\x41'\nA\necho MARK",
    ],
)
def test_a_command_bash_runs_after_or_inside_unusual_syntax_matches(command):
    action = triggers.Action(commands=(command,))

    assert triggers.matches(Trigger("command", r"^echo MARK"), action)


@pytest.mark.parametrize("command", ["case x in\necho) :;;\nesac", "(case x in\necho) :;;\nesac)"])
def test_a_case_pattern_is_not_a_command(command):
    action = triggers.Action(commands=(command,))

    assert not triggers.matches(Trigger("command", r"^echo\b"), action)


def test_a_substitution_in_a_quoted_heredoc_is_not_searched():
    action = triggers.Action(commands=("cat <<'A'\n$(\necho MARK\n)\nA",))

    assert not triggers.matches(Trigger("command", r"^echo MARK"), action)


def test_a_comment_is_not_searched():
    action = triggers.Action(commands=("git status  # then gh pr create",))

    assert not triggers.matches(Trigger("command", r"gh pr create"), action)


@pytest.mark.parametrize(
    "command",
    ["echo it's done; gh pr create", "echo ${v:-a\ngh pr create", "echo $((1 +\ngh pr create"],
)
def test_a_quote_or_expansion_that_never_closes_does_not_hide_later_commands(command):
    action = triggers.Action(commands=(command,))

    assert triggers.matches(Trigger("command", r"^gh pr create\b"), action)


@pytest.mark.parametrize(
    ("pattern", "path", "matched"),
    [
        ("*.py", "/src/app/main.py", True),
        ("*.py", "/src/app/main.pyc", False),
        ("tests/**/*.py", "/src/app/tests/unit/test_x.py", True),
        ("tests/**/*.py", "/src/app/tests/test_x.py", True),
        ("/src/*.md", "/src/notes/a.md", False),
        ("/src/**", "/src/notes/a.md", True),
        ("~/notes/*.md", f"{Path.home()}/notes/a.md", True),
    ],
)
def test_an_edit_glob(pattern, path, matched):
    action = triggers.Action(written=(Path(path),))

    assert triggers.matches(Trigger("edit", pattern), action) is matched


def test_create_matches_only_new_files():
    trigger = Trigger("create", "*.md")

    assert triggers.matches(trigger, triggers.Action(created=(Path("/n/new.md"),)))
    assert not triggers.matches(trigger, triggers.Action(written=(Path("/n/old.md"),)))


def test_a_prompt_regex_is_searched_in_the_user_s_message():
    trigger = Trigger("prompt", "(?i)\\bmerge\\b")

    assert triggers.matches(trigger, triggers.Action(prompt="Please Merge it"))
    assert not triggers.matches(trigger, triggers.Action(commands=("git merge",)))
