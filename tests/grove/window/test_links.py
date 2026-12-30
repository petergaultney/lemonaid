from unittest import mock

import pytest

from lemonaid.grove.window import links


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/a",
        "http://example.com",
        "mailto:ada@example.com",
        "obsidian://open?vault=v&file=x",
    ],
)
def test_allowed_links_go_to_the_system_opener(url):
    with mock.patch.object(links.system_open, "start") as start:
        links.open_link(url)

    assert start.call_args.args == (url,)


@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)", "ssh://host"])
def test_other_schemes_are_refused(url):
    with mock.patch.object(links.system_open, "start") as start:
        links.open_link(url)

    start.assert_not_called()
