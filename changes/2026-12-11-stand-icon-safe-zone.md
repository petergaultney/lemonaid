# Patch

#### Fixed

- **The installed stand's home-screen icon no longer shows a white ring.** Android crops the maskable icon more tightly than the old one allowed for, so it cut through the lemon's white pith; the lemon now sits inside the safe zone. The manifest names each icon with a hash of its bytes, so Chrome sees the change and updates an app that is already installed.
