# Minor

#### Added

- **`stand serve --lan` makes its own certificate for each home network when not given `--cert`.** On a new network, `stand pair --add-home` makes a CA for that network alone, signs the grove's certificate with it and drops the CA's key, then offers the CA to the phone at a one-time link with its fingerprint to check, before the pairing code. The certificate covers the laptop's whole /24, so a new DHCP address there needs only a new pairing; `pair --ca` offers the CA again for another device. Install the `pair` extra again, which now includes `cryptography`.
