# Patch

#### Fixed

- **`grove window remote` draws the grove again.** The remote window now keeps each remote grove's zoom, as the page asks; since v0.161.0 the page failed on a missing `zoom` and showed only the logo. A window too old to keep zoom leaves the views in browser storage.
- **`stand serve --lan` no longer logs a traceback from each change stream.** Detecting a page that hung up now works on HTTPS connections.
