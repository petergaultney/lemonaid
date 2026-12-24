"""A command inside `$(...)` or backticks is a command a trigger can match."""

import pytest

from lemonaid.docs import substitutions, triggers
from lemonaid.docs.frontmatter import Trigger


def _matches(command: str) -> bool:
    return triggers.matches(
        Trigger("command", r"^gh pr create\b"), triggers.Action(commands=(command,))
    )


@pytest.mark.parametrize(
    "command",
    [
        "url=$(gh pr create --draft)",
        'url="$(gh pr create --draft)"',
        "url=`gh pr create`",
        "A=1 B=$(GH_HOST=x gh pr create) echo done",
        'echo "made $(basename "$(gh pr create)")"',
        "url=$( (cd repo) ; gh pr create)",
        "url=$(gh pr create",
        "echo 'one' $(gh pr create) 'two'",
        "# don't stop here\nurl=$(gh pr create)",
        "cat <<EOF\ndon't $(gh pr create)\nEOF",
        "cat <<'EOF' > notes\nit's text\nEOF\nurl=$(gh pr create)",
        "cat <<END-MSG\ndon't $(gh pr create)\nEND-MSG\n'echo'",
        "cat <<-EOF\n\t`gh pr create`\n\tEOF",
        "echo $(date)#x $(gh pr create)",
        "echo `date`#x $(gh pr create)",
        r"echo `echo \`gh pr create\``",
        "url=`gh pr create",
        'echo "$(cat <<A\n$(gh pr create)\nA\n)"',
    ],
)
def test_a_substitution_s_command_matches(command):
    assert _matches(command)


@pytest.mark.parametrize(
    "command",
    [
        "echo 'run `gh pr create` next'",
        "echo 'run $(gh pr create) next'",
        r'echo "run \`gh pr create\` or \$(gh pr create)"',
        "echo hi # then `gh pr create`",
        "git commit -m \"$(cat <<'EOF'\nIt's how `gh pr create` works\nEOF\n)\"",
        "cat <<'EOF'\n$(gh pr create)\nEOF",
        "cat <<'END'MSG\n$(gh pr create)\nENDMSG",
        "cat <<\\EOF\n$(gh pr create)\nEOF",
        "(date)# $(gh pr create)",
        "echo $'it\\'s `gh pr create`'",
        "echo $(gh pr view)",
    ],
)
def test_text_that_only_looks_like_one_does_not(command):
    assert not _matches(command)


@pytest.mark.parametrize(
    "command",
    [
        "$(echo " * 3000 + "x" + ")" * 3000,
        "$(echo " * 3000,
        "$(cat <<A\n" * 3000 + "x",
        "".join(f"$(cat <<A{n}\n" for n in range(2000))
        + "x\n"
        + "".join(f"A{n}\n)\n" for n in reversed(range(2000))),
        "`" * 3001,
    ],
    ids=["nested", "unclosed", "heredocs-unclosed", "heredocs-nested", "backticks"],
)
def test_nesting_gives_no_more_text_than_the_command_has(command):
    """Each character is given once, so a hook's work can't grow with the square of a command."""
    assert sum(map(len, substitutions.bodies(command))) <= len(command)
