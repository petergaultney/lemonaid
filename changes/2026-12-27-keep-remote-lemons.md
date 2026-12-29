# Minor

#### Added

- **Keep other groves' lemons in your own, or follow a tree or block of theirs.** While looking around a [connected grove](docs/grove.md#keeping-lemons-from-other-groves), `space` selects lemons and `k` shows them here, or follows the tree or block so that lemons that join it appear and ones that leave it go. They stand in a group you choose, with keys of their own, and count toward attention while their grove answers.
- **Only what this machine shows changes.** The other grove's briefs, groups and tasks stay as they are, and a kept lemon can be opened, looked around and removed from here, but not edited.
- **Connect to a grove on the home network over HTTPS.** `lemonaid grove connect --ca ca.crt` trusts the certificate authority you made for a `stand serve --lan` machine, for that grove alone. `stand serve --no-push` lets a second server run beside one that already sends push notifications and that `stand pair` pairs with; `stand pair --lan` pairs with the home-network one.
- **Another grove's lemon opens in a window of lemonaid's own.** While the grove window is running, `enter` shows the lemon's page there, already paired and trusting that grove's authority, instead of in your browser.
