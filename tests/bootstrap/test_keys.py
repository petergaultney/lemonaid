import pytest

from lemonaid.front_end.tmux.bootstrap import keys

_LISTED = """\
bind-key    -T prefix <       display-menu -T "#[align=centre]x" l { swap-window -t :-1 }
bind-key -r -T prefix Up      select-pane -U
bind-key    -T prefix l       {bound}
bind-key    -T prefix L       switch-client -l
"""


@pytest.mark.parametrize(
    "bound, ours",
    [
        ('run-shell "lemonaid tmux scratch"', True),
        ('run-shell "lemonaid tmux scratch --size 40"', False),
        ("display-message 'lemonaid tmux scratch'", False),
        ("last-window", False),
    ],
)
def test_only_the_exact_binding_counts_as_lemonaids(bound: str, ours: bool) -> None:
    found = keys.bound_to("l", _LISTED.replace("{bound}", bound))

    assert found == bound
    assert keys.opens_inbox(found) is ours


def test_an_unbound_key_is_empty_though_menus_mention_it() -> None:
    listed = "\n".join(line for line in _LISTED.splitlines() if "{bound}" not in line)

    assert keys.bound_to("l", listed) == ""


def test_a_repeating_key_keeps_its_flag() -> None:
    assert keys.bound_to("Up", _LISTED) == "-r select-pane -U"
