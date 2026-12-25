import sqlite3

from lemonaid.inbox import migrations
from lemonaid.inbox.migrations import m037_group_colors_from_config as m037


def _groups(saved: dict[str, str]) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE lemon_groups (group_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,"
        " position REAL NOT NULL, color TEXT NOT NULL DEFAULT '')"
    )
    for i, (name, color) in enumerate(saved.items()):
        conn.execute(
            "INSERT INTO lemon_groups (name, position, color) VALUES (?, ?, ?)", (name, i, color)
        )
    return conn


def test_config_colors_fill_only_groups_without_a_saved_color(tmp_path, monkeypatch, capsys):
    config = tmp_path / "config.toml"
    config.write_text(
        '[tui.group_colors]\nwebapp = "#AABBCC"\nbilling = "#112233"\nrelay = "green"\nghost = "#000001"\n'
    )
    monkeypatch.setenv("LEMONAID_CONFIG", str(config))
    conn = _groups({"webapp": "", "billing": "#445566", "relay": ""})

    m037.migrate(conn)

    assert dict(conn.execute("SELECT name, color FROM lemon_groups")) == {
        "webapp": "#aabbcc",
        "billing": "#445566",
        "relay": "",
    }
    assert "'relay' is not a #rrggbb" in capsys.readouterr().err


def test_a_missing_config_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("LEMONAID_CONFIG", str(tmp_path / "absent.toml"))
    conn = _groups({"webapp": ""})

    m037.migrate(conn)

    assert conn.execute("SELECT color FROM lemon_groups").fetchone() == ("",)


def test_an_unreadable_config_is_reported_as_not_imported(tmp_path, monkeypatch, capsys):
    config = tmp_path / "config.toml"
    config.write_text("[tui.group_colors]\nwebapp = \n")
    monkeypatch.setenv("LEMONAID_CONFIG", str(config))
    conn = _groups({"webapp": ""})

    m037.migrate(conn)

    assert conn.execute("SELECT color FROM lemon_groups").fetchone() == ("",)
    assert "lemonaid group color" in capsys.readouterr().err


def test_the_migration_is_discovered_at_its_version():
    assert (m037.VERSION, m037.DESCRIPTION, m037.migrate) in migrations.discover_migrations()
