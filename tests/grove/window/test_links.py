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
    with mock.patch.object(links.subprocess, "Popen") as popen:
        links.open_link(url)

    assert popen.call_args.args[0][-1] == url


@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)", "ssh://host"])
def test_other_schemes_are_refused(url):
    with mock.patch.object(links.subprocess, "Popen") as popen:
        links.open_link(url)

    popen.assert_not_called()
