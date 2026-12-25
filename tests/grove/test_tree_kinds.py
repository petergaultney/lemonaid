from lemonaid.grove.layout import state
from lemonaid.grove.source import tree_kinds


def test_a_saved_choice_wins_over_the_configs_until_cleared():
    configured = ("pine",)
    assert tree_kinds.chosen(state.load(), configured) == configured
    assert tree_kinds.choose(["fir", "cedar"]) == ""
    assert tree_kinds.chosen(state.load(), configured) == ("fir", "cedar")
    assert tree_kinds.choices(configured)["saved"] == ["fir", "cedar"]
    assert tree_kinds.choose([]) == ""
    assert tree_kinds.chosen(state.load(), configured) == configured


def test_a_name_no_kind_has_is_refused_and_one_already_saved_is_passed_over():
    assert "no kind of tree is named oak" in tree_kinds.choose(["fir", "oak"])
    assert "kinds" not in state.load()
    assert tree_kinds.chosen({"kinds": ["oak"]}, ("pine",)) == ("pine",)
