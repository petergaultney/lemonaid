from lemonaid.grove.kinds import choosing, citrus, conifers

from ..shared import block, tree


def test_names_become_kinds_each_once_and_none_is_the_lemon_tree():
    assert choosing.kinds(["fir", "christmas", "fir"]) == conifers.ALL
    assert choosing.kinds([]) == choosing.kinds(["nothing"]) == (citrus.CITRUS,)
    assert choosing.unknown(["fir", "oak"]) == ["oak"]


def test_a_tree_keeps_its_kind_whatever_grows_beside_it():
    names = [f"tree{i}" for i in range(40)]
    alone = {
        name: choosing.grown([block("g", "1", tree(name))], conifers.ALL)[0].trees[0].kind
        for name in names
    }
    (together,) = choosing.grown([block("g", "1", *map(tree, names))], conifers.ALL)
    assert {t.key: t.kind for t in together.trees} == alone
    assert set(alone.values()) == set(conifers.ALL)


def test_a_bare_tree_is_the_kind_its_tree_was():
    (grown,) = choosing.grown([block("g", "1", *map(tree, "abcdefgh"))], conifers.ALL)
    assert [choosing.pick(t.key, grown.kinds) for t in grown.trees] == [t.kind for t in grown.trees]
