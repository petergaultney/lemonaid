"""What a page saves, and the token that finds it."""

import contextlib
import threading

from lemonaid.pages import state, store


def _page(tmp_path, owner="brief-a", name="form") -> store.Page:
    source = tmp_path / f"{owner}-{name}.html"
    source.write_text("<p>form</p>")
    return store.add(owner, name, source)[0]


def test_a_token_names_one_page_and_stops_finding_it_once_removed(tmp_path):
    page = _page(tmp_path)
    other = _page(tmp_path, "brief-b")

    assert state.token("brief-a", "form") == state.token("brief-a", "form")
    assert state.token("brief-a", "form") != state.token("brief-b", "form")
    assert state.by_token(state.token("brief-a", "form")).owner == page.owner
    assert state.by_token(state.token("brief-b", "form")).owner == other.owner
    store.remove("brief-a", "form")
    assert state.by_token(state.token("brief-a", "form")) is None


def test_a_page_saves_json_under_a_key_and_everything_reads_it_all(tmp_path):
    page = _page(tmp_path)

    assert state.save(page, "choice", b'{"picked": "beta"}') == ""
    assert state.save(page, "count", b"3") == ""

    assert state.load(page, "choice") == {"picked": "beta"}
    assert state.everything(page) == {"choice": {"picked": "beta"}, "count": 3}


def test_a_bad_key_a_non_json_value_and_too_much_are_refused(tmp_path, monkeypatch):
    page = _page(tmp_path)
    monkeypatch.setattr(state, "MAX_PAGE_BYTES", 10)

    assert "isn't a key" in state.save(page, "../escape", b"1")
    assert state.save(page, "k", b"not json") == "a value must be JSON"
    assert "at most 65536 bytes" in state.save(page, "k", b'"' + b"x" * 65 * 1024 + b'"')
    assert state.save(page, "a", b'"12345"') == ""
    assert "at most 10 bytes" in state.save(page, "b", b'"12345"')
    assert state.everything(page) == {"a": "12345"}


def test_saves_at_once_never_keep_more_than_a_page_may(tmp_path, monkeypatch):
    page = _page(tmp_path)
    monkeypatch.setattr(state, "MAX_PAGE_BYTES", 10)
    counted = threading.Barrier(2, timeout=0.5)
    listed = state.Path.glob

    def slow_glob(self, pattern):  # both saves count before either writes, unless one waits
        found = list(listed(self, pattern))
        with contextlib.suppress(threading.BrokenBarrierError):
            counted.wait()
        return iter(found)

    monkeypatch.setattr(state.Path, "glob", slow_glob)
    said = []
    saves = [
        threading.Thread(target=lambda k=k: said.append(state.save(page, k, b'"12345"')))
        for k in ("a", "b")
    ]
    for each in saves:
        each.start()
    for each in saves:
        each.join()

    assert sorted(said)[0] == "" and "at most 10 bytes" in sorted(said)[1]
    assert len(state.everything(page)) == 1
