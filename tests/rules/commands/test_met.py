from lemonaid.rules import commands, patterns
from tests.rules import shared


def test_a_pattern_needs_its_command_only_when_it_has_an_after_command(tmp_path):
    gated, free = patterns.load(
        shared.write(tmp_path, shared.AFTER_PUSH, shared.REVIEWER_ASK)
    ).patterns

    assert not commands.met(gated, set())
    assert commands.met(gated, {"merge-ask"})
    assert commands.met(free, set())
