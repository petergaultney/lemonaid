# Minor

#### Added

- **`lemonaid slack signin --print` signs in for another host.** It opens the sign-in window with an empty in-memory web store and prints the new session instead of saving it, to pipe to `ssh <host> lemonaid slack import`, so the host gets a Slack session of its own and the Mac keeps none of it.

#### Changed

- **`lemonaid for-lemons slack` now starts with reading a Slack link,** with `lemonaid slack message <link>`, so a lemon handed a link finds the command.
