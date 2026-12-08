# Minor

#### Added

- **Mail reaches a busy Codex lemon inside its running turn.** A lemon on Codex's shared daemon reads mail at its turn's next model request instead of after the turn ends; a message the turn misses goes through Codex's queue, so it may arrive twice but is never lost.
