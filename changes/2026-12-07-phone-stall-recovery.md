# Patch

#### Fixed

- **One request the server never answers no longer freezes the stand on a phone.** A lemon page's refresh reads give up after 20 seconds, so the next refresh runs, and the service worker shows a kept page after 8 seconds when the server doesn't answer a navigation.

#### Added

- **The stand logs where a stall starts.** `web-grove-connections.jsonl` records each connection's admission, TLS handshake, request and response under one connection id, and the page notes each refresh and how long each read took in `web-grove.jsonl`.
