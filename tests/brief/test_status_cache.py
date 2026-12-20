from lemonaid.brief import status, store


def test_same_brief_picks_up_new_status_words(monkeypatch):
    text = "# Work\n\nStatus: custom\n"
    monkeypatch.setattr(store, "states", lambda: ())
    assert status.split(text).status == ""
    monkeypatch.setattr(store, "states", lambda: ("custom",))
    assert status.split(text).status == "custom"
