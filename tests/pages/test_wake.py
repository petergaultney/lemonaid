"""A page's saves reach its lemon as one message every few seconds at most."""

import threading

from lemonaid.pages import wake


def test_the_first_save_wakes_at_once_and_later_ones_fold_into_one_message():
    sent, done = [], threading.Event()

    def send(owner, name, keys):
        sent.append((owner, name, sorted(keys)))
        if len(sent) == 2:
            done.set()

    tell = wake.waker(send, every=0.2)
    tell("brief-a", "form", "choice")
    tell("brief-a", "form", "choice")
    tell("brief-a", "form", "note")

    assert done.wait(2)
    assert sent == [("brief-a", "form", ["choice"]), ("brief-a", "form", ["choice", "note"])]


def test_each_page_has_its_own_pace():
    sent = []
    tell = wake.waker(lambda owner, name, keys: sent.append(name), every=60)
    tell("brief-a", "one", "k")
    tell("brief-a", "two", "k")

    assert sent == ["one", "two"]
