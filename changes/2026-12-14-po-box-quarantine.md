# Minor

#### Added

- **PO box mail held back as unverified waits in quarantine, and arrives once its sender is trusted.** It goes to `inbox/quarantine/` instead of `inbox/read/`, and lemonaid checks it again when the trust or holding settings change (a running watcher reloads them when the config file is saved) and otherwise hourly, delivering a message as new once it is no longer held. `keep_held_days` (default 30) says how long it waits.
