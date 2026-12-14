import threading
import time

from lemonaid import config as config_mod
from lemonaid import grove_name
from lemonaid.inbox.tui.views import usage_view
from lemonaid.usage import samples, settings


def test_unreadable_usage_reads_as_empty(monkeypatch):
    def boom(config) -> dict:
        raise ValueError("corrupt")

    monkeypatch.setattr(samples, "current_samples", boom)

    assert usage_view.read_samples(settings.UsageConfig()) == {}


def test_the_header_names_a_grove_given_a_name_or_a_color_in_that_color():
    named = usage_view._grove_chip(grove_name.GroveName("home-server", "#2e7d5b"))
    colored = usage_view._grove_chip(grove_name.GroveName("", "#f2f2f2"))

    assert usage_view._grove_chip(grove_name.GroveName()).plain == ""
    assert named.plain.startswith(" home-server ")
    assert str(named.spans[0].style) == "bold #f4f6fa on #2e7d5b"
    assert colored.plain.startswith(f" {grove_name.host()} ")
    assert str(colored.spans[0].style) == "bold #0b0e13 on #f2f2f2"


def test_a_read_that_waited_on_another_shares_its_result(monkeypatch):
    calls = []
    release = threading.Event()

    def slow(config):
        calls.append(1)
        release.wait(5)
        return {}

    monkeypatch.setattr(usage_view.samples, "current_samples", slow)
    config = config_mod.load_config().usage
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(usage_view.read_samples(config)))
        for _ in range(2)
    ]
    threads[0].start()
    while not calls:
        time.sleep(0.01)
    threads[1].start()
    time.sleep(0.05)
    release.set()
    for t in threads:
        t.join()

    assert len(calls) == 1 and results == [{}, {}]
    assert usage_view.latest_samples() == {}


def test_a_failed_read_replaces_the_cached_figures_and_is_shared(monkeypatch):
    config = config_mod.load_config().usage
    sample = samples.Sample(75, int(time.time()) + 3600, 300)
    monkeypatch.setattr(usage_view.samples, "current_samples", lambda c: {"a": sample})
    usage_view.read_samples(config)
    calls = []
    release = threading.Event()

    def failing(c):
        calls.append(1)
        release.wait(5)
        raise ValueError("corrupt")

    monkeypatch.setattr(usage_view.samples, "current_samples", failing)
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(usage_view.read_samples(config)))
        for _ in range(2)
    ]
    threads[0].start()
    while not calls:
        time.sleep(0.01)
    threads[1].start()
    time.sleep(0.05)
    release.set()
    for t in threads:
        t.join()

    assert len(calls) == 1 and results == [{}, {}]
    assert usage_view.latest_samples() == {}
