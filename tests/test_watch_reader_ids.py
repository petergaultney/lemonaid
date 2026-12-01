"""A doc reader's Brief-IDs: its attached brief's, and the ones it was rerolled from."""

from lemonaid.brief import attached, identity, reroll, store
from lemonaid.inbox import db
from lemonaid.watch import reader_ids


def _lemon(slug: str, channel: str, brief_id: str) -> str:
    path = store.briefs_dir() / f"{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {slug}\n\nBrief-ID: {brief_id}\n\nStatus: working\n")
    with db.connect() as conn:
        db.add(conn, channel, "", metadata={})
        attached.attach(conn, channel, path)
        return identity.ensure(conn, path)


def test_a_signature_gives_its_brief_id_and_the_ids_it_was_rerolled_from():
    _lemon("plan", "claude:plan", "FilmyBoy.plan")
    _lemon("other", "claude:other", "SkullHen.other")
    with db.connect() as conn:
        reroll.reroll(conn, store.briefs_dir() / "plan.md", "quickodd")

    assert reader_ids.of(["Quick Odd (Author)"]) == {"QuickOdd.plan", "FilmyBoy.plan"}
    assert reader_ids.of(["QuickOdd"]) == {"QuickOdd.plan", "FilmyBoy.plan"}


def test_a_name_no_attached_brief_holds_gives_nothing():
    _lemon("plan", "claude:plan", "FilmyBoy.plan")

    assert reader_ids.of(["Claude"]) == frozenset()
