from lemonaid import config, stand_config


def test_parse_reads_the_keys_and_defaults_the_rest():
    assert stand_config.parse({"prefix": "C-a"}) == stand_config.StandConfig(
        "C-a", "prefix", "h", "b"
    )


def test_parse_warns_and_keeps_the_default_for_a_blank_key(capsys):
    assert stand_config.parse({"literal": " "}).literal == "h"
    assert "[stand] literal" in capsys.readouterr().err


def test_page_cdns_default_to_three_and_take_any_list_of_https_origins(capsys):
    assert stand_config.parse({}).page_cdns == stand_config.PAGE_CDNS
    assert stand_config.parse({"page_cdns": []}).page_cdns == ()
    chosen = stand_config.parse({"page_cdns": ["https://cdn.example/", "https://esm.sh"]})
    assert chosen.page_cdns == ("https://cdn.example", "https://esm.sh")
    assert capsys.readouterr().err == ""


def test_page_cdns_drop_what_isnt_an_https_origin_and_warn(capsys):
    mixed = stand_config.parse(
        {"page_cdns": ["http://cdn.example", "https://ok.example", "https://x/y"]}
    )

    assert mixed.page_cdns == ("https://ok.example",)
    assert "[stand] page_cdns" in capsys.readouterr().err


def test_a_web_table_is_named_as_moved_to_stand_and_turns_cdns_off(capsys):
    assert stand_config.parse({}, old_table=True) == stand_config.StandConfig(page_cdns=())
    assert "[web] is now [stand]" in capsys.readouterr().err


def test_cdns_listed_under_stand_still_count_beside_a_web_table():
    chosen = stand_config.parse({"page_cdns": ["https://esm.sh"]}, old_table=True)

    assert chosen.page_cdns == ("https://esm.sh",)


def test_the_loader_turns_cdns_off_only_while_a_web_table_remains():
    def cdns(data: dict) -> tuple[str, ...]:
        return config._parse_config(data).stand.page_cdns

    assert cdns({}) == stand_config.PAGE_CDNS
    assert cdns({"web": {"page_cdns": []}}) == ()
    assert cdns({"web": {}, "stand": {"page_cdns": ["https://esm.sh"]}}) == ("https://esm.sh",)
