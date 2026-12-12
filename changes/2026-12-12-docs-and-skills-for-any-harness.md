# Minor

### Added

- `lemonaid hooks docs-event --harness NAME` gives docs to a lemon in a harness lemonaid installs no hooks for. That harness's own plugin sends it one JSON event per turn, tool call or restart, and adds the context it prints or blocks the call it refuses. A package's `harness` key matches the name the plugin passes ([doc-delivery.md](docs/doc-delivery.md#other-harnesses)).
- `lemonaid skills install --harness NAME` takes any harness name. A harness other than Claude or Codex gets only the rendered copy, in `<state>/skills/NAME`, which later installs and upgrade refreshes keep current. Section markers can name any harness.
