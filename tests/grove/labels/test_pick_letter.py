from lemonaid.grove.layout.labels import LETTERS, pick_letter


def test_prefers_word_initials_then_other_letters():
    assert pick_letter("dev harness", set()) == "d"
    assert pick_letter("dev harness", {"d"}) == "h"
    assert pick_letter("dev harness", {"d", "h"}) == "e"


def test_never_gives_out_the_leads_letter():
    assert pick_letter("lemon", set()) == "e"


def test_a_capitalized_name_still_gets_a_lowercase_letter():
    assert pick_letter("Stray inbox cards", {"s"}) == "i"
    assert pick_letter("Stray inbox cards", set()) == "s"


def test_only_plain_letters_are_given():
    assert pick_letter("été 2026", set()) == "t"


def test_past_the_letters_a_comma_letter_is_given():
    assert pick_letter("anything", set(LETTERS)) == ",a"
    assert pick_letter("anything", {*LETTERS, ",a"}) == ",b"
    assert pick_letter("anything", {*LETTERS, *(f",{c}" for c in LETTERS)}) == ""
