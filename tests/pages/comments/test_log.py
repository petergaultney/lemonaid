import threading

from lemonaid.pages import store
from lemonaid.pages.comments import log, threads

from .shared import page


def test_a_reply_joins_its_thread_and_names_the_comment_before_it(tmp_path):
    on = page(tmp_path)
    first = log.add(on, "Ada", "why?")[0]
    second = log.add(on, "Pine", "because", first["id"], by="lemon")[0]
    third = log.add(on, "Ada", "I see", first["id"])[0]
    log.add(on, "Ada", "another thing")

    assert (second["re"], third["re"]) == (first["id"], second["id"])
    one, two = threads.of(log.read(on))
    assert [c["body"] for c in one.comments] == ["why?", "because", "I see"]
    assert one.waiting and two.waiting
    assert log.add(on, "Pine", "done", third["id"], by="lemon")[1]
    assert not threads.of(log.read(on))[0].waiting


def test_sending_again_with_the_same_key_adds_nothing(tmp_path):
    on = page(tmp_path)
    first, added, _ = log.add(on, "Ada", "why?", key="k1")
    again, added_again, _ = log.add(on, "Ada", "why?", key="k1")

    assert added and not added_again
    assert again == first and len(log.read(on)) == 1


def test_resolving_twice_then_reopening_leaves_an_open_thread(tmp_path):
    on = page(tmp_path)
    first = log.add(on, "Ada", "why?")[0]["id"]

    assert log.resolve(on, first, "Ada") == log.resolve(on, first, "Pine") == ""
    assert threads.of(log.read(on))[0].resolved
    assert log.reopen(on, first) == ""
    assert not threads.of(log.read(on))[0].resolved
    assert (
        log.resolve(on, "zzz", "Ada") and log.reopen(on, "zzz") and log.add(on, "A", "b", "zzz")[2]
    )


def test_writers_at_once_lose_nothing(tmp_path):
    on = page(tmp_path)
    root = log.add(on, "Ada", "start")[0]["id"]

    def write(n: int) -> None:
        for each in range(20):
            log.add(on, f"w{n}", str(each), root)
            log.resolve(on, root, f"w{n}")
            log.reopen(on, root)

    writers = [threading.Thread(target=write, args=(n,)) for n in range(5)]
    for each in writers:
        each.start()
    for each in writers:
        each.join()

    assert len(log.read(on)) == 101
    assert len({r["id"] for r in log.read(on)}) == 101


def test_limits_and_a_damaged_line(tmp_path, monkeypatch):
    on = page(tmp_path)
    assert log.add(on, "Ada", " ")[2] and log.add(on, "Ada", "x" * (log.MAX_BODY + 1))[2]
    log.add(on, "Ada", "line\N{LINE SEPARATOR}separator\nnewline")
    with open(log.path_of(on), "a") as f:
        f.write("{half\n")

    assert [r["body"] for r in log.read(on)] == ["line\N{LINE SEPARATOR}separator\nnewline"]
    monkeypatch.setattr(log, "MAX_BYTES", 10)
    assert "at most" in log.add(on, "Ada", "more")[2]


def test_comments_outlast_a_new_version_of_the_page_but_not_its_removal(tmp_path):
    on = page(tmp_path)
    log.add(on, "Ada", "why?")
    page(tmp_path)
    assert len(log.read(on)) == 1

    store.remove("brief-a", "form")
    assert log.read(on) == [] and not list(on.path.parent.glob("form*"))
    assert log.add(on, "Ada", "too late")[2] == "this page was removed"
    assert not log.path_of(on).exists()


def test_a_comment_after_an_interrupted_write_is_kept(tmp_path):
    on = page(tmp_path)
    first = log.add(on, "Ada", "one")[0]
    with open(log.path_of(on), "a") as f:
        f.write('{"id": "zzz", "bo')

    assert log.add(on, "Ada", "two", first["id"])[1]
    assert [r["body"] for r in log.read(on)] == ["one", "two"]


def test_writing_while_the_page_is_replaced_and_removed_leaves_nothing_behind(tmp_path):
    on = page(tmp_path)
    problems = []

    def write() -> None:
        for _ in range(60):
            problems.append(log.add(on, "Ada", "x")[2])

    writer = threading.Thread(target=write)
    writer.start()
    for _ in range(20):
        page(tmp_path)
    assert set(problems) <= {""}
    store.remove("brief-a", "form")
    writer.join()

    assert set(problems) <= {"", "this page was removed"}
    assert not log.path_of(on).exists()
