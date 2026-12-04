# Minor

#### Changed

- **PO box mail can always be answered.** `tell <owner>/<lemon>` from a lemon with a brief opens the sender's own PO box first, and the message carries a `Reply-To:` line; the recipient's label says to reply with `lemonaid tell <that address>`.
- **A message to a lemon with no PO box is held instead of refused.** It waits at `requests/<owner>/<lemon>/` in the shared folder, and that lemon's watcher opens its box and delivers it.
- **A lemon opens its own PO box with `brief po-box --self`.** Setting up `[po-box]` is the only confirmation, and the card is written at once instead of on the watcher's next pass.
