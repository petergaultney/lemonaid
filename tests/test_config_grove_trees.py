import os

from lemonaid import config


def test_grove_trees_is_a_kind_or_a_list_and_reports_what_it_does_not_know(capsys):
    assert config._grove_trees("christmas") == ("christmas",)
    assert config._grove_trees(["fir", "pine"]) == ("fir", "pine")
    assert capsys.readouterr().err == ""
    assert config._grove_trees(["fir", "oak"]) == ("fir",)
    assert config._grove_trees(3) == ("citrus",)
    assert "'oak'" in capsys.readouterr().err


def test_grove_trees_follows_an_edit_to_the_config_file(monkeypatch, tmp_path):
    path = tmp_path / "config.toml"
    monkeypatch.setenv("LEMONAID_CONFIG", str(path))
    assert config.grove_trees() == ("citrus",)

    for changed, named in enumerate(("christmas", "pine"), start=1):
        path.write_text(f'[tui]\ngrove_trees = "{named}"\n')
        os.utime(path, (changed, changed))
        assert config.grove_trees() == (named,)
