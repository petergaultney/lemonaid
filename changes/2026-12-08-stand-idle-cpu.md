# Patch

#### Fixed

- **A running `stand serve` and the grove window use far less CPU while idle.** Each refresh, every 3 seconds, re-read every brief and re-listed terminals from scratch; they now keep what they parsed and re-read only briefs that changed.
