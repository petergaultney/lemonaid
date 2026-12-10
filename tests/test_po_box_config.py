from pathlib import Path

from lemonaid.po_box_config import Folder, parse


def test_a_single_root_is_one_folder_owned_by_user(monkeypatch):
    monkeypatch.setenv("USER", "sam")

    config = parse({"root": "/post", "keep_read_days": 3})

    assert config.folders == (Folder(Path("/post"), "sam"),) and config.keep_read_days == 3


def test_folders_follow_the_top_level_root_each_with_its_own_or_the_shared_owner(monkeypatch):
    monkeypatch.setenv("USER", "sam")

    config = parse(
        {
            "root": "/mine",
            "owner": "lime",
            "folders": [
                {"root": "/team", "owner": "sam.k"},
                {"root": "/other"},
                {"root": "/mine", "owner": "again"},
            ],
        }
    )

    assert config.folders == (
        Folder(Path("/mine"), "lime"),
        Folder(Path("/team"), "sam.k"),
        Folder(Path("/other"), "lime"),
    )


def test_no_root_anywhere_means_no_po_boxes():
    assert parse({}).folders == ()


def test_a_folder_with_an_unsafe_owner_is_left_out(capsys):
    config = parse(
        {"folders": [{"root": "/team", "owner": "../x"}, {"root": "/ok", "owner": "kim"}]}
    )

    assert config.folders == (Folder(Path("/ok"), "kim"),)
    assert "owner" in capsys.readouterr().err
