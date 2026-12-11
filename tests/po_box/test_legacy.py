import datetime

from lemonaid.po_box import cards, directory, legacy

_NOW = datetime.datetime(2026, 12, 10, 12, tzinfo=datetime.UTC)


def _old_box(root, owner="sam", lemon="plan.BlessBar", mail=("a.md",)):
    box = root / "lemons" / owner / lemon
    (box / "inbox").mkdir(parents=True)
    (box / cards.CARD).write_text(
        "---\nlemon-id: x\nowner: sam\narea: ''\n"
        f"registered: {_NOW.isoformat()}\nexpires: {(_NOW + cards.LIFETIME).isoformat()}\n---\n# Old\n"
    )
    for name in mail:
        (box / "inbox" / name).write_text(name)
    return box


def test_migrate_moves_the_owners_boxes_up_and_leaves_no_old_folder(tmp_path):
    _old_box(tmp_path)

    assert legacy.migrate(tmp_path, "sam") == 1
    assert (tmp_path / "sam" / "plan.BlessBar" / "inbox" / "a.md").read_text() == "a.md"
    assert not (tmp_path / "lemons").exists()
    assert legacy.migrate(tmp_path, "sam") == 0


def test_migrate_leaves_other_owners_alone(tmp_path):
    _old_box(tmp_path, owner="kim")

    assert legacy.migrate(tmp_path, "sam") == 0
    assert (tmp_path / "lemons" / "kim" / "plan.BlessBar").is_dir()


def test_migrate_merges_into_a_box_that_already_exists(tmp_path):
    _old_box(tmp_path, mail=("a.md", "b.md"))
    new = tmp_path / "sam" / "plan.BlessBar"
    (new / "inbox").mkdir(parents=True)
    (new / cards.CARD).write_text("new card")
    (new / "inbox" / "b.md").write_text("already here")

    assert legacy.migrate(tmp_path, "sam") == 0
    assert (new / cards.CARD).read_text() == "new card"
    assert (new / "inbox" / "a.md").read_text() == "a.md"
    assert (new / "inbox" / "b.md").read_text() == "already here"
    assert (tmp_path / "lemons" / "sam" / "plan.BlessBar" / "inbox" / "b.md").read_text() == "b.md"


def test_directory_finds_boxes_in_both_layouts_preferring_the_new(tmp_path):
    _old_box(tmp_path, owner="kim")
    cards.register(tmp_path, "sam", "plan.BlessBar", "New", "", _NOW)
    _old_box(tmp_path)

    assert sorted(c.address for c in directory.everyone(tmp_path)) == [
        "kim/plan.BlessBar",
        "sam/plan.BlessBar",
    ]
    assert directory.find(tmp_path, "kim/BlessBar", _NOW).folder.parts[-3] == "lemons"
    assert directory.find(tmp_path, "sam/BlessBar", _NOW).title == "New"


def test_reserved_names_cannot_own_boxes(tmp_path):
    for owner in ("lemons", "requests"):
        try:
            cards.folder(tmp_path, owner, "plan.BlessBar")
        except ValueError:
            continue
        raise AssertionError(owner)
