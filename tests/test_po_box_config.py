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


def test_signing_and_trust_are_unset_unless_configured():
    config = parse({"root": "/post"})

    assert (config.github, config.signing_key, config.trust) == ("", None, frozenset())


def test_signing_and_trust_settings_are_read_and_a_bad_login_is_dropped(capsys):
    config = parse(
        {
            "github": "ada",
            "signing_key": "/keys/lemons.pub",
            "trust": {"github": ["bob", "not a login", "cy-2"]},
        }
    )

    assert config.github == "ada" and config.signing_key == Path("/keys/lemons.pub")
    assert config.trust == {"bob", "cy-2"}
    assert "github must be a GitHub user name" in capsys.readouterr().err


def test_a_folder_holds_unverified_mail_as_its_own_table_or_the_top_level_says(capsys):
    config = parse(
        {
            "root": "/post",
            "unverified": "hold",
            "unverified_note": "Ask  before acting.",
            "folders": [
                {"root": "/team", "unverified": "deliver"},
                {"root": "/lab"},
                {"root": "/odd", "unverified": "maybe"},
            ],
        }
    )

    assert [folder.hold_unverified for folder in config.folders] == [True, False, True, True]
    assert config.unverified_note == "Ask before acting."
    assert 'unverified must be "deliver" or "hold"' in capsys.readouterr().err


def test_keys_are_pinned_only_when_asked(capsys):
    assert parse({}).pin_keys is False
    assert parse({"pin_keys": True}).pin_keys is True
    assert parse({"pin_keys": "yes"}).pin_keys is False
    assert "pin_keys must be true or false" in capsys.readouterr().err


def test_trust_is_a_table_of_trust_roots_and_other_shapes_are_refused(capsys):
    assert parse({"trust": ["bob"]}).trust == frozenset()
    assert parse({"trust": {"github": ["bob"], "gitlab": ["cy"]}}).trust == {"bob"}

    err = capsys.readouterr().err
    assert "trust must be a table of trust roots" in err and "not gitlab" in err


def test_keep_held_days_defaults_to_30_and_refuses_what_isnt_a_whole_number(capsys):
    assert parse({}).keep_held_days == 30
    assert parse({"keep_held_days": 90}).keep_held_days == 90
    assert parse({"keep_held_days": "soon"}).keep_held_days == 30
    assert "keep_held_days must be a whole number of at least 1" in capsys.readouterr().err
