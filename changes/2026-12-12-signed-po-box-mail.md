# Minor

#### Added

- **PO box mail can be signed and checked against the sender's SSH keys on GitHub.** Set `github` and `signing_key` under `[po-box]` to sign with a key held in `ssh-agent`, and `trust = { github = [...] }` to label incoming mail verified, unverified or forged; a forged message's body is held back. `unverified = "hold"`, for all folders or one, holds back unverified mail too, and `unverified_note` adds your own words to the label of unverified mail that is delivered. `lemonaid po-box keys` refetches trusted users' keys from GitHub at once, and with `pin_keys = true`, a trusted user's newly added keys verify only after `lemonaid po-box keys --accept`. Unset, mail is sent and labeled as before. See [Signed mail](docs/po-box.md#signed-mail).
