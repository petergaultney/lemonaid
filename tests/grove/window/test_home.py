"""The local grove window's own page: the switcher first, the logo inline, and its kept list."""

import json

from lemonaid.grove.window import home


def test_the_page_runs_the_switcher_first_with_the_list_it_kept():
    html = home.html('[{"name": "home", "url": "http://home-server:8770/"}]')

    assert (
        html.index("window.groveStore") < html.index("const KEY =") < html.index("function layOut(")
    )
    assert json.dumps('[{"name": "home", "url": "http://home-server:8770/"}]') in html
    assert 'window.groveSelf = "";' in html
    assert 'id="logo" src="data:image/svg+xml;base64,' in html


def test_a_page_with_nothing_kept_starts_with_no_list():
    assert "let kept = null;" in home.html("")


def test_a_kept_name_that_looks_like_markup_stays_inside_the_script():
    kept = json.dumps([{"name": "</script><b>", "url": "http://home-server:8770/"}])

    html = home.html(kept)
    first = html.index("<script>")

    assert html.index("</script>", first) > html.index("const KEY =")
    assert json.loads(json.loads(html.split("let kept = ", 1)[1].split(";\n", 1)[0])) == json.loads(
        kept
    )
