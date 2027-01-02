"""Fitting an event's offers under Claude's cap."""

from lemonaid.docs import compose, frontmatter, harness_docs, offers, start


def _offer(path, body: str, reminder: str = "", source: str = "package") -> offers.Offer:
    path.write_text(body)
    return offers.Offer(frontmatter.Doc(path=path, reminder=reminder), "", {source: "team"})


def _state() -> dict:
    return {"calls": 0, "delivered": {}, "shadowed": {}}


def test_many_docs_too_long_to_fit_are_named_within_the_cap(tmp_path):
    state = _state()
    given = [_offer(tmp_path / f"long-{i}.md", "x" * 10_000) for i in range(70)]

    first = compose.compose(state, {}, given, harness_docs.CLAUDE_LIMIT)
    second = compose.compose(state, {}, given, harness_docs.CLAUDE_LIMIT)

    assert 0 < len(first.context()) <= harness_docs.CLAUDE_LIMIT
    assert len(second.context()) <= harness_docs.CLAUDE_LIMIT
    named = {e["doc"] for o in (first, second) for e in o.entries}
    assert len(named) == len(first.entries) + len(second.entries)


def test_a_pointer_that_doesn_t_fit_waits_for_a_later_call(tmp_path):
    state = _state()
    most = harness_docs.CLAUDE_LIMIT - len(compose._REFUSAL)
    big = tmp_path / "big.md"
    nearly_full = _offer(big, "b" * (most - len(start.block(big, "")) - 10))
    too_long = _offer(tmp_path / "huge.md", "h" * 20_000)

    first = compose.compose(state, {}, [nearly_full, too_long], harness_docs.CLAUDE_LIMIT)
    second = compose.compose(state, {}, [nearly_full, too_long], harness_docs.CLAUDE_LIMIT)

    assert [e["delivery"] for e in first.entries] == ["full"]
    assert [e["delivery"] for e in second.entries] == ["pointer"]


def test_a_doc_too_long_to_fit_is_named_with_its_reminder(tmp_path):
    offer = _offer(tmp_path / "huge.md", "h" * 20_000, "Ask before merging.", "trigger")

    given = compose.compose(_state(), {}, [offer], compose.CLAUDE_LIMIT)

    assert "read it now" in given.context()
    assert "Ask before merging." in given.context()
    assert [e["delivery"] for e in given.entries] == ["pointer"]


def test_a_reminder_that_doesn_t_fit_leaves_the_pointer_alone(tmp_path):
    offer = _offer(tmp_path / "huge.md", "h" * 20_000, "r" * 10_000, "trigger")

    given = compose.compose(_state(), {}, [offer], compose.CLAUDE_LIMIT)

    assert given.context() == f"{offer.doc.path} applies to what you are doing; read it now."
