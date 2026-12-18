import re
import subprocess
import typing as ty

import pytest

from lemonaid.docs import shell

_BASH_MAJOR_VERSION: ty.Final = int(
    subprocess.run(
        ["/bin/bash", "-c", "echo ${BASH_VERSINFO[0]}"], capture_output=True, text=True
    ).stdout
)
# Bash 3.2, macOS's /bin/bash, can't parse `case` inside `$(...)`.
_NEEDS_BASH_4: ty.Final = pytest.mark.skipif(_BASH_MAJOR_VERSION < 4, reason="Bash 3.2")


@pytest.mark.parametrize(
    "script",
    [
        pytest.param("echo $((1<<x))\nprintf '%s\\n' MARK", id="arithmetic"),
        pytest.param(": # <<EOF\nprintf '%s\\n' MARK", id="comment"),
        pytest.param(": # it's\nprintf '%s\\n' MARK; echo 'x'", id="apostrophe-in-comment"),
        pytest.param(": <<EO'F'\nbody\nEOF\nprintf '%s\\n' MARK", id="mixed-quotes"),
        pytest.param(": <<EOF/x\nbody\nEOF/x\nprintf '%s\\n' MARK", id="slash"),
        pytest.param(": <<EOF\r\nbody\r\nEOF\r\nprintf '%s\\n' MARK", id="crlf"),
        pytest.param(": <<9EOF\nprintf '%s\\n' MARK\n9EOF", id="digit"),
        pytest.param(": <<EOF-9\nprintf '%s\\n' MARK\nEOF-9", id="dash-digit"),
        pytest.param(": <<EOF\nEOF \nprintf '%s\\n' MARK\nEOF", id="trailing-space"),
        pytest.param(": <<-EOF\n\tprintf '%s\\n' MARK\n\tEOF", id="dash-tabs"),
        pytest.param(": <<EOF\nprintf '%s\\n' MARK\nEOF\nprintf '%s\\n' MARK", id="after-body"),
        pytest.param(": <<A <<'B'\nprintf a\nA\nprintf '%s\\n' MARK\nB", id="two-heredocs"),
        pytest.param(": <<EOF\nnever closed\nprintf '%s\\n' MARK", id="unclosed-heredoc"),
        pytest.param("echo '<<EOF'\nprintf '%s\\n' MARK", id="quoted-opener"),
        pytest.param(": <<< '<<EOF'\nprintf '%s\\n' MARK", id="herestring"),
        pytest.param(r"echo \; \' && printf '%s\n' MARK", id="escaped-semicolon-and-quote"),
        pytest.param("true && \\\nprintf '%s\\n' MARK", id="continuation"),
        pytest.param("echo \"$(\nprintf '%s\\n' MARK\n)\"", id="quoted-substitution"),
        pytest.param('echo "$(printf "%s\\n" MARK)"', id="nested-quotes-in-substitution"),
        pytest.param(": <<EOF\nEO\\\nF\nprintf '%s\\n' MARK", id="continued-delimiter"),
        pytest.param(": <<'EOF'\nEO\\\nF\nprintf '%s\\n' MARK\nEOF", id="quoted-no-continuation"),
        pytest.param(": <<EOF\nbody\\\\\nEOF\nprintf '%s\\n' MARK", id="even-backslashes-in-body"),
        pytest.param(": <<EO\\\nF\nbody\nEOF\nprintf '%s\\n' MARK", id="continuation-in-opener"),
        pytest.param(
            ": <<\\\nEOF\nbody\nEOF\nprintf '%s\\n' MARK", id="continuation-before-opener"
        ),
        pytest.param(
            ": <<\"EO\\$F\"\nbody\nEO$F\nprintf '%s\\n' MARK", id="escape-in-quoted-delimiter"
        ),
        pytest.param(
            ": word\\\n# <<EOF\nprintf '%s\\n' MARK\nEOF", id="continued-word-not-comment"
        ),
        pytest.param("echo \"$( (true); printf '%s\\n' MARK )\"", id="subshell-in-substitution"),
        pytest.param('echo ${v:-<<EOF}\nprintf "%s\\n" MARK', id="parameter-expansion"),
        pytest.param("echo ${UNSET_VAR:-'{'}\nprintf '%s\\n' MARK", id="quoted-brace-in-expansion"),
        pytest.param(
            "echo ${UNSET_VAR:-{a}}\nprintf '%s\\n' MARK", id="nested-braces-in-expansion"
        ),
        pytest.param(
            "echo \"${UNSET_VAR:-$(true; printf '%s\\n' MARK)}\"", id="substitution-in-expansion"
        ),
        pytest.param("echo $'a\\' <<EOF'\nprintf '%s\\n' MARK", id="ansi-c-quote"),
        pytest.param("((1<<1))\nprintf '%s\\n' MARK", id="arithmetic-command"),
        pytest.param("for ((i=0; i<1; i++)); do printf '%s\\n' MARK; done", id="arithmetic-for"),
        pytest.param(": <<$'A'\nA\nprintf '%s\\n' MARK", id="ansi-c-delimiter"),
        pytest.param(": x\\ #; printf '%s\\n' MARK", id="escaped-space-before-hash"),
        pytest.param("cat <<A\n$(\nprintf '%s\\n' MARK\n)\nA", id="substitution-in-heredoc"),
        pytest.param("cat <<'A'\n$(\nprintf '%s\\n' MARK\n)\nA", id="quoted-heredoc-literal"),
        pytest.param(
            "echo \"$(case x in x)\nprintf '%s\\n' MARK\nesac)\"",
            id="case-in-substitution",
            marks=_NEEDS_BASH_4,
        ),
        pytest.param("case x in x) printf '%s\\n' MARK;; esac", id="case-arm"),
        pytest.param("echo \"`\nprintf '%s\\n' MARK\n`\"", id="backticks"),
        pytest.param("(cd / && printf '%s\\n' MARK)", id="subshell"),
        pytest.param("cat <(printf '%s\\n' MARK)", id="process-substitution"),
        pytest.param("{ true; printf '%s\\n' MARK; }", id="group"),
        pytest.param("case x in (x) printf '%s\\n' MARK;; esac", id="case-pattern-paren"),
        pytest.param("case x in\nprintf) :;;\nesac", id="case-pattern-not-a-command"),
        pytest.param("case x in a|x) printf '%s\\n' MARK;; esac", id="case-pattern-alternatives"),
        pytest.param(
            "cat <<EOF\n$\\\n(printf '%s\\n' MARK)\nEOF", id="continued-substitution-in-heredoc"
        ),
        pytest.param("cat <<$'\\x41'\nA\nprintf '%s\\n' MARK", id="ansi-c-escape-in-delimiter"),
        pytest.param("(case x in\nprintf) :;;\nesac)", id="case-pattern-in-subshell"),
        pytest.param("(case x in x) printf '%s\\n' MARK;; esac)", id="case-arm-in-subshell"),
        pytest.param("echo 'a; printf %s MARK'", id="quoted-separator"),
        pytest.param('echo "a\nprintf %s MARK"', id="quoted-newline"),
    ],
)
def test_a_printf_is_a_simple_command_exactly_when_bash_runs_it(script):
    bash = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True, timeout=5)
    bash_ran_it = "MARK" in bash.stdout.splitlines()

    commands = list(shell.yield_simple_commands(script))

    assert any(re.match(r"\s*printf\b", c) for c in commands) is bash_ran_it, commands


def test_nesting_past_the_limit_keeps_the_commands():
    depth = 340
    script = 'unset v\necho "' + "${v:-" * depth + "MARK" + "}" * depth + '"\n'

    commands = [c.strip() for c in shell.yield_simple_commands(script)]

    assert commands[0] == "unset v"
    assert commands[1].startswith('echo "${v:-')


@pytest.mark.parametrize("opener", ["${v:-", "$(("])
def test_a_scan_over_its_step_budget_falls_back_to_splitting_at_every_separator(opener):
    script = ": " + opener * 1000 + "\necho MARK\n"

    commands = list(shell.yield_simple_commands(script))

    assert commands == shell._FALLBACK_SEPARATOR.split(script)
