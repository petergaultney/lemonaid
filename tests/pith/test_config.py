import pytest

from pith import config


@pytest.mark.parametrize(
    ("toml", "author"),
    [
        ('[plugin.pith]\nauthor = "Caleb Gregory"\n', "Caleb Gregory"),
        ('plugin = "unrelated"\n', None),
        ("[plugin]\npith = 3\n", None),
        ('[plugin.pith]\nauthor = ""\n', None),
        ("", None),
    ],
)
def test_the_author_comes_from_plugin_pith_or_nowhere(tmp_path, monkeypatch, toml, author) -> None:
    path = tmp_path / "config.toml"
    path.write_text(toml)
    monkeypatch.setenv("LEMONAID_CONFIG", str(path))

    assert config.load() == config.Config(author=author)
