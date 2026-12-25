from lemonaid.grove.layout import state
from lemonaid.grove.source import tree_kinds


def test_a_saved_choice_wins_over_the_configs_until_cleared():
    configured = ("pine",)
    assert tree_kinds.chosen(configured) == configured
    assert tree_kinds.choose(["fir", "cedar"]) == ""
    assert tree_kinds.chosen(configured) == ("fir", "cedar")
    assert tree_kinds.choices(configured)["saved"] == ["fir", "cedar"]
    assert tree_kinds.choose([]) == ""
    assert tree_kinds.chosen(configured) == configured


def test_an_older_lemonaid_saving_the_layout_leaves_the_choice():
    tree_kinds.choose(["christmas"])
    state.save({"version": state.VERSION, "plots": {}, "trees": {}})
    assert tree_kinds.saved_choice() == ("christmas",)


def test_a_name_no_kind_has_is_refused_and_one_already_saved_is_passed_over():
    assert "no kind of tree is named oak" in tree_kinds.choose(["fir", "oak"])
    assert tree_kinds.saved_choice() == ()
    chosen = state.path().with_name("grove-trees.json")
    state.save({"kinds": ["oak"]}, chosen)
    assert tree_kinds.chosen(("pine",)) == ("pine",)
    chosen.write_text("not json")
    assert tree_kinds.chosen(("pine",)) == ("pine",)
