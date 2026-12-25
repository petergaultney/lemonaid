from lemonaid import config


def test_grove_trees_is_a_kind_or_a_list_and_reports_what_it_does_not_know(capsys):
    assert config._grove_trees("christmas") == ("christmas",)
    assert config._grove_trees(["fir", "pine"]) == ("fir", "pine")
    assert capsys.readouterr().err == ""
    assert config._grove_trees(["fir", "oak"]) == ("fir",)
    assert config._grove_trees(3) == ("citrus",)
    assert "'oak'" in capsys.readouterr().err
