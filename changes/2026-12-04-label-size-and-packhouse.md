# Patch

#### Fixed

- **`+` and `-` in the grove window and web grove change the label size on every press.** Zoomed in past a view's fit, the text was held at a fixed maximum, so presses changed nothing visible until the size dropped below it.

#### Changed

- **The packhouse in the grove window and web grove keeps its own label size.** `+` and `-` in the packhouse change only its text, so it can be larger than the other blocks; the other blocks still share one size.
