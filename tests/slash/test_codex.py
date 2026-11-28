from lemonaid.slash import codex
from lemonaid.slash.entry import Command


def test_skills_are_the_enabled_ones_typed_with_a_dollar():
    found = codex.skills(
        {
            "data": [
                {
                    "cwd": "/work",
                    "skills": [
                        {"name": "brief", "description": "Update your brief", "enabled": True},
                        {"name": "off", "description": "Turned off", "enabled": False},
                    ],
                }
            ]
        }
    )

    assert found == [Command("$brief", "", "Update your brief")]


def test_read_offers_the_built_ins_when_codex_cannot_list_skills(tmp_path):
    assert codex.read(tmp_path, 1.0) == list(codex.BUILT_IN)  # tests start no app server
