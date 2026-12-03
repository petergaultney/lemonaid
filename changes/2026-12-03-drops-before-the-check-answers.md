# Patch

#### Fixed

- **A tree or block let go in the stand or the grove window is saved even before its spot has been checked.** It used to go back to its old place without a word whenever the server was slow to answer; the server checks the spot again and says why if it refuses.
- **A drag asks the server about its spot once it pauses for 80 ms, and one spot at a time.** It asked about every grove unit the pointer passed, and on a large grove the questions piled up until each took seconds.
