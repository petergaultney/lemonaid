# Patch

#### Fixed

- **The web grove's pan, zoom and text size are kept by the viewer, not the server.** A browser keeps them in its own storage for each grove, and the grove window keeps them on its own machine for each grove it shows, so another laptop, monitor or browser no longer inherits a zoom set elsewhere. Text size is now kept per window size like the views, and a window within 10% of a kept size, in width and height, reuses it; zoom kept in `grove-window.json` by earlier versions is ignored, and each view opens at its fit once.
