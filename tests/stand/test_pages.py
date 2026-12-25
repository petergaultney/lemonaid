"""The pages `stand serve` sends: each runs the web grove's scripts before its own."""

import json
import re
import shutil
import subprocess
import zlib

import pytest

from lemonaid import keys, stand_config
from lemonaid.config import KeybindingsConfig
from lemonaid.stand import pages


def test_the_grove_gets_the_shim_before_its_own_scripts():
    page = pages.canvas(stand_config.StandConfig(), pages.Grove())

    assert page.index("window.pywebview = {api") < page.index("window.groveData = async")


def test_every_page_gets_the_web_keys_before_its_own_scripts():
    keys = stand_config.StandConfig(prefix="C-a")
    for page in (
        pages.canvas(keys, pages.Grove()),
        pages.lemon(keys, pages.Grove()),
        pages.groups(keys, pages.Grove()),
        pages.vaults(keys, pages.Grove()),
    ):
        given = page.index(
            'window.groveKeys = {"prefix": "C-a", "home": "prefix", "literal": "h", "brief": "b"}'
        )
        assert given < page.index("<script>", given)


def test_every_page_links_the_icons_that_are_served():
    served = pages.served(stand_config.StandConfig(), pages.Grove())
    for name in ("grove", "lemon", "groups", "vaults"):
        head = served[name][0].decode().split("</head>")[0]
        assert 'href="icon.svg"' in head and 'href="apple-touch-icon.png"' in head
        assert 'rel="manifest" href="manifest.webmanifest"' in head
    assert served["icon.svg"][0].startswith(b"<svg")
    assert served["apple-touch-icon.png"][0].startswith(b"\x89PNG")
    installed = json.loads(served["manifest.webmanifest"][0])
    assert (installed["name"], installed["short_name"]) == ("lemonaid", "lemonaid")
    named = pages.served(stand_config.StandConfig(), pages.Grove("barn"))["manifest.webmanifest"][0]
    assert json.loads(named)["short_name"] == "barn"
    assert {each["sizes"] for each in installed["icons"]} == {"192x192", "512x512"}
    assert [each["src"] for each in installed["icons"] if each.get("purpose") == "maskable"]
    assert all(served[each["src"]][0].startswith(b"\x89PNG") for each in installed["icons"])


def test_a_grove_with_a_color_recolors_its_icons_and_the_phones_bar():
    plain = pages.served(stand_config.StandConfig(), pages.Grove())
    blue = pages.served(stand_config.StandConfig(), pages.Grove("barn", "#3a7bd5"))

    assert json.loads(blue["manifest.webmanifest"][0])["theme_color"] == "#3a7bd5"
    assert '<meta name="theme-color" content="#3a7bd5">' in blue["groups"][0].decode()
    assert 'window.groveName = "barn"' in blue["groups"][0].decode()
    for name in ("icon.svg", "icon-192.png", "icon-512.png", "icon-maskable.png"):
        assert blue[name][0] != plain[name][0]
    assert blue["badge.png"] == plain["badge.png"]


def test_the_maskable_icon_is_white_around_the_lemon():
    """A phone that pads it a second time shows its edges, on the white Android draws behind."""
    for grove in (pages.Grove(), pages.Grove("barn", "#3a7bd5")):
        icon = pages.served(stand_config.StandConfig(), grove)["icon-maskable.png"][0]
        length = int.from_bytes(icon[33:37])
        assert icon[37:41] == b"IDAT"
        # A PNG's first pixel is stored as itself whatever its row's filter.
        assert zlib.decompressobj().decompress(icon[41 : 41 + length])[1:4] == b"\xff\xff\xff"


def test_a_phone_gets_the_groups_and_a_tablet_the_grove():
    assert pages.for_phone("Mozilla/5.0 (Android 17; Mobile; rv:160.0) Gecko/160.0 Firefox/160.0")
    assert pages.for_phone("Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) Mobile/15E148")
    assert not pages.for_phone("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15")


def test_every_page_rewrites_vault_links_before_its_own_scripts_run():
    for page in (
        pages.lemon(stand_config.StandConfig(), pages.Grove()),
        pages.vaults(stand_config.StandConfig(), pages.Grove()),
    ):
        assert page.index("window.groveVaults =") < page.index("<script>", page.index("groveKeys"))


def test_the_lemon_page_gets_the_scripts_it_calls_before_its_own():
    page = pages.lemon(stand_config.StandConfig(), pages.Grove())

    assert page.index("window.groveReadNews = ") < page.index("window.groveReadNews()")


def test_the_settings_page_gets_the_usage_chart_before_its_own_scripts():
    page = pages.settings(stand_config.StandConfig(), pages.Grove())

    assert page.index("function usageChartSvg") < page.index("window.groveUsage = ")
    assert page.index("window.groveUsage = ") < page.index("window.groveUsage.html(")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node to parse the pages' scripts")
def test_every_served_pages_scripts_parse(tmp_path):
    served = pages.served(stand_config.StandConfig(), pages.Grove())
    for name, (content, kind) in served.items():
        if not kind.startswith("text/html"):
            continue
        for at, script in enumerate(re.findall(r"<script>(.*?)</script>", content.decode(), re.S)):
            path = tmp_path / f"{name}-{at}.js"
            path.write_text(script)
            checked = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
            assert checked.returncode == 0, f"{name} script {at}: {checked.stderr}"


def test_a_wide_screens_bars_override_each_pages_own_styles():
    keys, grove = stand_config.StandConfig(), pages.Grove()
    for page in (pages.lemon, pages.groups, pages.vaults, pages.settings):
        head = page(keys, grove).split("</head>")[0]
        last = head[head.rindex("<style>") :]

        assert "@media (min-width: 761px)" in last


def test_every_phone_page_can_draw_the_groves_counts_in_its_title_bar():
    keys, grove = stand_config.StandConfig(), pages.Grove()
    for page in (pages.lemon, pages.groups, pages.vaults, pages.settings):
        drawn = page(keys, grove)

        assert drawn.index("window.attentionChips = ") < drawn.index('fetch("api/attention"')


def test_the_lemon_page_takes_the_configured_thread_keys():
    bound = keys.of_threads(KeybindingsConfig(new_thread="left_parenthesis", next_thread=""))
    page = pages.served(stand_config.StandConfig(), pages.Grove(), bound)["lemon"][0].decode()

    assert '"new_thread": "(", "next_thread": "", "reply_thread": "R", "fold_thread": "z"' in page
    assert page.index("window.groveThreadKeys = ") < page.index("window.groveThreadKeys,")
