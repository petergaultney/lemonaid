"""Copying a page in: a file or a folder, checked, and swapped in whole."""

import os

from lemonaid.pages import state, store


def _folder(tmp_path, files: dict[str, str]):
    source = tmp_path / "source"
    for inside, text in files.items():
        (source / inside).parent.mkdir(parents=True, exist_ok=True)
        (source / inside).write_text(text)
    return source


def test_a_file_becomes_the_pages_index_and_its_title_names_it(tmp_path):
    source = tmp_path / "chart.html"
    source.write_text("<html><head><title> Cost\n by week </title></head></html>")

    page, problem = store.add("brief-a", "cost", source)

    assert problem == ""
    assert (page.path / "index.html").read_text() == source.read_text()
    assert page.title == "Cost by week"
    assert [p.name for p in store.of("brief-a")] == ["cost"]


def test_a_folder_is_copied_with_its_subfolders(tmp_path):
    source = _folder(tmp_path, {"index.html": "<p>hi</p>", "lib/plot.js": "x", "data.json": "{}"})

    page, problem = store.add("brief-a", "plot", source)

    assert problem == ""
    assert (page.path / "lib" / "plot.js").read_text() == "x"
    assert page.title == "plot"


def test_what_a_page_may_not_hold_is_refused(tmp_path):
    no_index = _folder(tmp_path / "a", {"page.html": ""})
    a_binary = _folder(tmp_path / "b", {"index.html": "", "run.sh": ""})
    reserved = _folder(tmp_path / "c", {"index.html": "", "_lemonaid/page.js": ""})
    linked = _folder(tmp_path / "d", {"index.html": ""})
    os.symlink("/etc/hosts", linked / "hosts.txt")

    for source, said in (
        (no_index, "no index.html"),
        (a_binary, "run.sh"),
        (reserved, "_lemonaid/"),
        (linked, "symlink"),
    ):
        page, problem = store.add("brief-a", "x", source)
        assert page is None and said in problem
    assert store.add("brief-a", "Not A Name", no_index)[1].startswith("'Not A Name' isn't")
    assert store.of("brief-a") == []


def test_replacing_a_page_keeps_what_it_saved_and_removing_it_takes_both(tmp_path):
    source = _folder(tmp_path, {"index.html": "one"})
    page, _ = store.add("brief-a", "form", source)
    assert state.save(page, "answer", b'{"ok": true}') == ""

    (source / "index.html").write_text("two")
    page, _ = store.add("brief-a", "form", source)

    assert (page.path / "index.html").read_text() == "two"
    assert state.load(page, "answer") == {"ok": True}
    store.see("brief-a", "form", str(page.changed))
    assert store.seen("brief-a", "form") == str(page.changed)
    assert store.remove("brief-a", "form")
    assert store.seen("brief-a", "form") == ""
    assert store.of("brief-a") == []
    assert not (page.path.parent / "form.state").exists()
    assert not store.remove("brief-a", "form")


def test_each_briefs_pages_are_its_own_newest_first(tmp_path):
    source = _folder(tmp_path, {"index.html": ""})
    store.add("brief-a", "old", source)
    store.add("brief-a", "new", source)
    store.add("brief-b", "other", source)
    os.utime(store.folder("brief-a", "old"), ns=(1, 1))

    assert [p.name for p in store.of("brief-a")] == ["new", "old"]
    assert [(p.owner, p.name) for p in store.everyone()] == [
        ("brief-a", "new"),
        ("brief-a", "old"),
        ("brief-b", "other"),
    ]
