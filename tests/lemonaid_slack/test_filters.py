import os

import pytest

from lemonaid_slack import config, filters


def _program(directory, name="watch.sh"):
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\ncat >/dev/null\n")
    path.chmod(0o755)
    return path


def test_a_program_in_the_folder_or_below_runs_in_its_own_folder(tmp_path):
    top, below = _program(tmp_path), _program(tmp_path / "ada", "eyes.py")

    assert filters.find("watch.sh", tmp_path) == filters.Filter(
        "watch.sh", (str(top),), str(tmp_path)
    )
    assert filters.find("ada/eyes.py", tmp_path).cwd == str(below.parent)
    assert filters.find(str(below), tmp_path).argv == (str(below),)


def test_a_symlink_put_in_the_folder_may_point_anywhere(tmp_path):
    elsewhere = _program(tmp_path / "elsewhere")
    (tmp_path / "filters").mkdir()
    (tmp_path / "filters" / "linked").symlink_to(elsewhere)

    assert filters.find("linked", tmp_path / "filters").argv == (
        str(tmp_path / "filters" / "linked"),
    )


@pytest.mark.parametrize("name", ["../outside.sh", "/bin/sh", "ada/../../outside.sh", ".", ""])
def test_a_program_outside_the_folder_is_refused(tmp_path, name):
    _program(tmp_path, "outside.sh")
    with pytest.raises(filters.Refused, match="not in"):
        filters.find(name, tmp_path / "filters")


def test_a_missing_or_unrunnable_program_is_refused(tmp_path):
    (tmp_path / "plain").write_text("not a program")
    for name in ("missing", "plain"):
        with pytest.raises(filters.Refused, match="no executable program"):
            filters.find(name, tmp_path)


def test_editing_the_program_changes_its_fingerprint(tmp_path):
    program = _program(tmp_path)
    found = filters.find("watch.sh", tmp_path)
    before = filters.fingerprint(found)
    os.utime(program, ns=(1, 1))

    assert filters.fingerprint(found) != before


def test_the_folder_defaults_beside_the_config_file_and_can_be_set(tmp_path, monkeypatch):
    monkeypatch.setenv("LEMONAID_CONFIG", str(tmp_path / "lemonaid.toml"))

    assert config.parse({}).filters_dir == tmp_path / "slack-filters"
    assert str(config.parse({"filters_dir": "~/mine"}).filters_dir) == os.path.expanduser("~/mine")


def test_a_relative_folder_is_taken_from_the_config_file_wherever_lemonaid_runs(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LEMONAID_CONFIG", str(tmp_path / "conf" / "config.toml"))
    found = []
    for where in (tmp_path / "one", tmp_path / "two"):
        where.mkdir()
        monkeypatch.chdir(where)
        found.append(config.parse({"filters_dir": "tools"}).filters_dir)

    assert found == [tmp_path / "conf" / "tools"] * 2
