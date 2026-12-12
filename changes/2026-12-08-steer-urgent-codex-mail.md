# Minor

#### Added

- **`tell --urgent` reaches a busy Codex lemon inside its running turn.** With `[codex] steer_urgent_mail = true`, a lemon on Codex's shared daemon reads urgent mail at its turn's next model request instead of after the turn ends; anything else still goes through Codex's queue, and the receipt says `steered` once the turn has read it.
