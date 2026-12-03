# Minor

#### Changed

- **`stand serve` on the tailnet answers only requests that name it** by its address, its MagicDNS name or, on `127.0.0.1`, `localhost`, so a website can't reach it by pointing its own name at the address. `--also-host` adds another name. See docs/stand.md.
- **`stand serve --lan` needs `--cert` and `--key`,** since over plain HTTP anyone on the network could copy a paired browser's cookie.

#### Fixed

- A browser behind `tailscale serve` can no longer switch the server's terminal, or name the grove by sending its own `X-Forwarded-For`.
- The stand refuses a call from an unpaired browser before reading its body, closes a connection that sends nothing for a minute, and serves at most 64 connections at once, so slow requests can't create unbounded threads.
- The lemon page loads `marked` and DOMPurify from cdnjs only when they match the hashes it pins, and the phone app caches only checked copies.
