from lemonaid import web_config


def test_parse_reads_the_keys_and_defaults_the_rest():
    assert web_config.parse({"prefix": "C-a"}) == web_config.WebConfig("C-a", "prefix", "h", "b")


def test_parse_warns_and_keeps_the_default_for_a_blank_key(capsys):
    assert web_config.parse({"literal": " "}).literal == "h"
    assert "[web] literal" in capsys.readouterr().err


def test_page_cdns_default_to_three_and_take_any_list_of_https_origins(capsys):
    assert web_config.parse({}).page_cdns == web_config.PAGE_CDNS
    assert web_config.parse({"page_cdns": []}).page_cdns == ()
    chosen = web_config.parse({"page_cdns": ["https://cdn.example/", "https://esm.sh"]})
    assert chosen.page_cdns == ("https://cdn.example", "https://esm.sh")
    assert capsys.readouterr().err == ""


def test_page_cdns_drop_what_isnt_an_https_origin_and_warn(capsys):
    mixed = web_config.parse(
        {"page_cdns": ["http://cdn.example", "https://ok.example", "https://x/y"]}
    )

    assert mixed.page_cdns == ("https://ok.example",)
    assert "[web] page_cdns" in capsys.readouterr().err
