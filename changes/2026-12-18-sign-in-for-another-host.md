# Minor

#### Added

- **`lemonaid slack signin --print` signs in for another host.** It opens the sign-in window with an empty in-memory web store and prints the new session instead of saving it, to pipe to `ssh <host> lemonaid slack import`, so the host gets a Slack session of its own and the Mac keeps none of it.
