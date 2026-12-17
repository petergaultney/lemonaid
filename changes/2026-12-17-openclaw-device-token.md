# Minor

### Changed

- OpenClaw: lemonaid signs in to the gateway with the token the gateway issued its device, once it has one, so `gateway.auth.token` can move into OpenClaw's secrets store. It needs the shared token as a plain value only for its first sign-in, and again if the gateway refuses the device token.
