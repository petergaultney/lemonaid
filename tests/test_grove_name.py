import pytest

from lemonaid import grove_name
from lemonaid.inbox import db


def test_a_grove_has_no_name_until_given_one(tmp_path):
    with db.connect(tmp_path / "lemonaid.db") as conn:
        assert grove_name.read(conn) == grove_name.UNNAMED


def test_saving_cleans_the_name_and_color_and_replaces_what_was_there(tmp_path):
    with db.connect(tmp_path / "lemonaid.db") as conn:
        grove_name.save(conn, "old", "#000000")
        saved = grove_name.save(conn, ' Tōkyō "q"\x07 ', "#2E7D5B")

        assert saved == grove_name.GroveName('Tōkyō "q"', "#2e7d5b")
        assert grove_name.read(conn) == saved


def test_each_database_is_its_own_grove(tmp_path):
    with db.connect(tmp_path / "a.db") as a, db.connect(tmp_path / "b.db") as b:
        grove_name.save(a, "home", "")

        assert grove_name.read(b) == grove_name.UNNAMED


def test_saving_refuses_a_color_that_isnt_six_hex_digits(tmp_path):
    with db.connect(tmp_path / "lemonaid.db") as conn:
        with pytest.raises(ValueError, match="not a color"):
            grove_name.save(conn, "desk", "blue")
        assert grove_name.read(conn) == grove_name.UNNAMED


def test_ink_reads_on_the_color_behind_it():
    assert grove_name.ink("#f2d94e") == "#0b0e13"
    assert grove_name.ink("#2e7d5b") == "#f4f6fa"
