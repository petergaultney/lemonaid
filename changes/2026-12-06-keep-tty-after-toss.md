# Patch

#### Fixed

- **A tossed lemon's card no longer lingers in the inbox with no brief.** A hook that fired as the terminal closed erased the card's recorded terminal, and a card without one is never archived; it now keeps the terminal it had.
