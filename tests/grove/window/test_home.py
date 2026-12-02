"""The local grove window's own page: the switcher first, the logo inline, and its kept list."""

import json

from lemonaid import grove_name
from lemonaid.grove.window import home

UNNAMED = grove_name.GroveName()


def test_the_page_runs_the_switcher_first_with_the_list_it_kept():
    html = home.html('[{"name": "home", "url": "http://home-server:8770/"}]', UNNAMED)

    assert (
        html.index("window.groveStore") < html.index("const KEY =") < html.index("function layOut(")
    )
    assert json.dumps('[{"name": "home", "url": "http://home-server:8770/"}]') in html
    assert 'window.groveSelf = "";' in html
    assert 'id="logo" src="data:image/svg+xml;base64,' in html


def test_a_page_with_nothing_kept_starts_with_no_list():
    assert "let kept = null;" in home.html("", UNNAMED)


def test_a_kept_name_that_looks_like_markup_stays_inside_the_script():
    kept = json.dumps([{"name": "</script><b>", "url": "http://home-server:8770/"}])

    html = home.html(kept, UNNAMED)
    first = html.index("<script>")

    assert html.index("</script>", first) > html.index("const KEY =")
    assert json.loads(json.loads(html.split("let kept = ", 1)[1].split(";\n", 1)[0])) == json.loads(
        kept
    )


def test_the_page_takes_the_configured_name_and_color_and_knows_its_host():
    html = home.html("", grove_name.GroveName("desk", "#2e7d5b"))

    assert 'window.groveName = "desk";' in html
    assert 'window.groveColor = "#2e7d5b";' in html
    assert f"window.groveHost = {json.dumps(grove_name.host())};" in html
    assert 'window.groveName = "";' in home.html("", UNNAMED)
