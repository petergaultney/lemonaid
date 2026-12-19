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
        # The pilot's shadow-log cases: a script piped in that only mentions the words.
        (r"\bduckdb\b", "python3 - notes.md <<'EOF'\nimport duckdb\nEOF"),
        (r"build\.py", 'python3 - <<"EOF"\nprint("run build.py")\nEOF'),
        (r"^git commit", "cat > msg.txt <<'EOF'\ngit commit -m x\nEOF"),
        (r"^git commit", "cat <<-'EOF'\n\tgit commit -m x\n\tEOF"),
        (r"^gh pr create", "cat <<'A' <<'B'\none\nA\ngh pr create\nB"),
        # A quoted string on an earlier line doesn't stop the skip.
        (r"\bduckdb\b", "echo \"start; go\"\npython3 - <<'EOF'\nimport duckdb\nEOF"),
    ],
)
def test_a_command_regex_does_not_match_inside_a_quoted_heredoc(pattern, command):
    action = triggers.Action(commands=(command,))

    assert not triggers.matches(Trigger("command", pattern), action)


@pytest.mark.parametrize(
    ("pattern", "command"),
    [
        # The line that opens the heredoc is still searched.
        (r"^python3? -\s*<<", "python3 - <<'EOF'\nprint(1)\nEOF"),
        (r"^gh pr create", "cat > body.md <<'EOF' && gh pr create\ntext\nEOF"),
        # So is everything after the closing line.
        (r"^gh pr create", "cat > body.md <<'EOF'\ntext\nEOF\ngh pr create"),
        (r"^gh pr create", "cat <<-'EOF'\n\ttext\n\tEOF\ngh pr create"),
        # Lines without a quoted heredoc split as before.
        (r"^echo MARK", "(( $(\necho MARK >&2\necho 1\n) ))"),
        # Bash runs the substitutions in an unquoted heredoc's body, so it is searched.
        (r"^gh pr create", "cat <<EOF\n$(\ngh pr create\n)\nEOF"),
        # A line that also opens an unquoted heredoc keeps both bodies.
        (r"^gh pr create", "cat <<A <<'B'\none\nA\ngh pr create\nB"),
        # Without its closing line, a body is kept, so a misread opener can't hide commands.
        (r"^gh pr create", "echo \"<<'EOF'\"\ngh pr create"),
        # A closing line with trailing spaces doesn't close the heredoc.
        (r"^gh pr create", "cat <<'EOF'\nEOF \ngh pr create"),
        # An opener inside quotes or a comment isn't one, even when a later line
        # looks like its closing line.
        (r"^gh pr create", "printf '%s' \"<<'true'\"\ngh pr create\ntrue"),
        (r"^gh pr create", ": # <<'true'\ngh pr create\ntrue"),
        # A quoted prefix of a longer word isn't the delimiter.
        (r"^gh pr create", ": <<'true'END\nbody\ntrueEND\ngh pr create\ntrue"),
        # An unquoted heredoc's body isn't searched for openers.
        (r"^gh pr create", ": <<OUTER\n<<'true'\nOUTER\ngh pr create\ntrue"),
        # A continued opener line goes on before the body starts.
        (r"^gh pr create", ": <<'EOF' && \\\ngh pr create\nbody\nEOF"),
        # We don't parse expansions or arithmetic, so a line with one is kept, and so is
        # everything after it.
        (r"^gh pr create", "echo ${v:-<<'true' }\ngh pr create\ntrue"),
        (r"^gh pr create", "echo $((1 << 'true' ))\ngh pr create\ntrue"),
        # A substitution after the opener can end on a later line, before the body.
        (r"^gh pr create", ": <<'EOF' $(\ngh pr create\n)\nbody\nEOF"),
        (r"^gh pr create", ": <<'EOF' <(\ngh pr create\n)\nbody\nEOF"),
        (r"^gh pr create", ": <<'EOF' =(\ngh pr create\n)\nbody\nEOF"),  # zsh
        # A `#` after an escaped blank is part of the word, not a comment.
        (r"^gh pr create", ": word\\ # <<OUTER\n<<'true'\nOUTER\ngh pr create\ntrue"),
        # A substitution on the opener line ends skipping, so the body is kept.
        (r"\bduckdb\b", "cd \"$(pwd)\" && python3 - <<'EOF'\nimport duckdb\nEOF"),
    ],
)
def test_a_command_regex_matches_outside_a_quoted_heredoc_body(pattern, command):
    action = triggers.Action(commands=(command,))

    assert triggers.matches(Trigger("command", pattern), action)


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
