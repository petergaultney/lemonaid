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
