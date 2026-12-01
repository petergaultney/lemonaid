# Minor

#### Added

- **A lemon's stand page shows text left typed, unsent, in its tmux input box, with a button to clear it.** That text is what makes the stand refuse to send, so clearing it lets the next send through. Clearing checks the pane before each round of backspaces and never types into a dialog.

#### Fixed

- **`tell`, autoresume and the stand no longer type into a draft whose first line is empty.** They used to count a Claude input box as empty when only its first line was.
