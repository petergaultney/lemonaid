from lemonaid.pages import store


def page(tmp_path, owner="brief-a", name="form") -> store.Page:
    source = tmp_path / f"{owner}-{name}"
    source.mkdir(exist_ok=True)
    (source / "index.html").write_text("<p>The quick brown fox</p>")
    (source / "data.json").write_text("{}")
    return store.add(owner, name, source)[0]


ANCHOR = {"quote": "brown fox", "prefix": "quick ", "suffix": "", "start": 10, "end": 19}
