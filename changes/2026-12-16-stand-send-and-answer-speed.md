# Patch

#### Fixed

- **A lemon page shows its send box whenever a message can reach the lemon.** A lemon that nothing can type into or mail shows no box, and the page says why; a refused terminal send now also says why mail couldn't take it.
- **Answering a Claude lemon's question from its page takes less time.** The key presses no longer list every running process before each key, and the waits poll for the terminal to redraw instead of sleeping.
