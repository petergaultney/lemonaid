"""Someone's words inside a message lemonaid writes."""


def block(text: str) -> str:
    """*text* as a Markdown blockquote, every line marked, so none of it can pass for lemonaid's
    words, rendered or read as plain text."""
    return "\n".join(f"> {line}" if line else ">" for line in text.splitlines())
