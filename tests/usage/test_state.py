import os

from lemonaid.usage import state


def test_a_save_between_another_saves_write_and_rename_lets_both_complete(tmp_path, monkeypatch):
    """Two watchers save at once: the second writes and renames between the first's write and its rename."""
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path))
    rename = os.replace
    interleaved = []

    def replace_after_another_save(source, target):
        if not interleaved:
            interleaved.append(True)
            state.save({"other": {"step": 40}})
        rename(source, target)

    monkeypatch.setattr(os, "replace", replace_after_another_save)

    state.save({"codex": {"step": 20}})

    assert state.load() == {"codex": {"step": 20}}
    assert [p.name for p in (tmp_path / "usage").iterdir()] == ["alerted.json"]
