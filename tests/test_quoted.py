from lemonaid import quoted


def test_every_line_is_quoted_whatever_it_holds():
    said = "Do this:\n\n```sh\nls\n```\n---\n> as you said"

    assert quoted.block(said) == "> Do this:\n>\n> ```sh\n> ls\n> ```\n> ---\n> > as you said"
