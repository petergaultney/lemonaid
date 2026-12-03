from lemonaid.brief import migrate, sections

_HEAD = "# T\n\nStatus: active\n\n## Now\n\n- Next: x\n"
_DOCS = "| Doc | Purpose |\n|---|---|\n| a | b |"
_PRS = "| PR | Purpose |\n|---|---|\n| [#1](https://github.com/o/r/pull/1) | b |"


def _names(text: str) -> list[str]:
    return [h.name for h in sections.scan(text) if h.level >= 2]


def test_new_prs_goes_above_an_existing_docs():
    text = f"{_HEAD}\n## Docs\n\n{_DOCS}\n\n## Watching\n\nx\n"
    assert _names(sections.insert(text, "PRs", _PRS.splitlines())) == [
        "Now",
        "PRs",
        "Docs",
        "Watching",
    ]


def test_new_docs_goes_below_an_existing_prs():
    text = f"{_HEAD}\n## PRs\n\n{_PRS}\n\n## Watching\n\nx\n"
    assert _names(sections.insert(text, "Docs", _DOCS.splitlines())) == [
        "Now",
        "PRs",
        "Docs",
        "Watching",
    ]


def test_legacy_subheadings_insert_in_order():
    text = f"{_HEAD}\n### Docs\n\n{_DOCS}\n"
    assert _names(sections.insert(text, "PRs", _PRS.splitlines(), level=3)) == [
        "Now",
        "PRs",
        "Docs",
    ]


def test_projection_shows_prs_before_docs_for_either_layout():
    for text in (
        f"{_HEAD}\n## Docs\n\n{_DOCS}\n\n## PRs\n\n{_PRS}\n",
        f"{_HEAD}\n### Docs\n\n{_DOCS}\n\n### PRs\n\n{_PRS}\n",
    ):
        names = _names(sections.projected(text))
        assert names.index("PRs") < names.index("Docs")


def test_migrate_promotes_prs_before_docs():
    text = f"{_HEAD}\n### Docs\n\n{_DOCS}\n\n### PRs\n\n{_PRS}\n"
    assert _names(migrate.layout(text)) == ["Now", "PRs", "Docs"]
