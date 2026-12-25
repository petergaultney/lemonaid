# Minor

#### Added

- **Switch a Claude or Codex lemon's model from its page on the stand** with `/model <name>`, picked from the models that harness offers. It lasts for that session and leaves your default for new sessions alone; a Codex model comes with its default reasoning effort.
- **The stand's menu lists the models an OpenClaw lemon can use** after `/model `, which OpenClaw runs itself as before.

#### Fixed

- **`/model <name>` sent from the stand no longer gets stuck in the lemon's terminal**, unsent in Codex or waiting at Claude's "Switch model?" confirmation. A name the harness doesn't offer is refused with the ones it does.
- **A Claude lemon whose name is as wide as its terminal takes what you send it from the stand again.** lemonaid didn't recognize its prompt, so a message or a command such as `/effort` went to it as mail.
