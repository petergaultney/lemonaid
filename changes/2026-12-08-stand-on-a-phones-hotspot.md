# Minor

#### Added

- **The stand serves your phone while the laptop is tethered to its Android hotspot.** Give `stand serve --lan` a name your DNS points at the laptop with `--hotspot-name` (`{address}` in it is the laptop's address with dashes, as in `{address}.sslip.io`), and its certificate with `--hotspot-cert` and `--hotspot-key`. On a hotspot it answers only that phone, closing other devices' connections before TLS; `docs/stand.md` covers choosing the name and the certificate recipe.
- **`stand pair --add-home`** records another network's router as home beside the ones already recorded.

#### Changed

- **The certificate recipe in `docs/stand.md` puts the name constraints on an intermediate CA and deletes the root's key.** Chrome on Android ignores name constraints on a root you install, so a CA made by the old recipe can vouch for any site to the phone while its key exists.
